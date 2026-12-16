"""Robot-side bringup: one launch for both data collection and inference.

  ros2 launch deictic_bringup bringup.launch.py mode:=collect|infer

Both modes run the same stack: the go2_ros2_sdk WebRTC bridge plus joystick teleop through
twist_mux (configs/topics.yaml). The joystick nodes are started here, not by go2's
robot.launch.py: go2 doesn't remap teleop_twist_joy, so it published on cmd_vel at
NaVILA's priority instead of cmd_vel_joy. The joystick (cmd_vel_joy, priority 10) overrides
cmd_vel (priority 5) while its enable button is held, so it stays the safety override in infer
mode too (configs/robots/roxy.yaml, go2_teleop_node). The only
difference between modes is who else runs:
  collect  a human drives with the joystick; the recorder writes the bag (build step 4)
  infer    navila_node publishes cmd_vel from NaVILA's decisions. Dry run unless
           enable_motion:=true. Server URL from NAVILA_SERVER_URL. policy:=streamvln (POLICY in .env)
           drives with the trained StreamVLN adapter's server instead.

Robot IP and AES key come from the environment (GO2_IP / GO2_AES_KEY in .env, passed
in as ROBOT_IP / ROBOT_AES_KEY by docker/compose/ros.yml).

The Orbbec on the Pi (`make pi-up`) sends only its JPEG stream over Wi-Fi; orbbec_decode turns
it back into a raw image here, orbbec/color/image_decoded, which navila_node reads when
NAVILA_CAMERA_TOPIC points at it. Without the Pi it just waits.

stt:=true (both modes) listens to the mic on this machine: stt_node transcribes, and wake_router
sends "Hey Roxy, <instruction>" to navila/instruction and any sentence starting with "stop" at
once (audio_stt). Set STT=false in .env on a machine without the mic. wake_router runs either
way: it also takes requests typed on the dashboard (stt/typed), for a hall too noisy for the mic.

voice:=true (VOICE=true + GEMINI_API_KEY in .env) adds spoken replies (voice): dialog_node asks
Gemini whether a request is a command (sent to navila/instruction word for word) or a question
(answered aloud), tts_node speaks through the Pi's speaker (`make pi-up`). wake_router then stops
forwarding requests itself.

speaker:=false (SPEAKER=false in .env) is voice without the Pi: dialog_node only logs its replies
and never mutes the mic, and tts_node is not started.

gesture:=drive|tricks (GESTURE in .env; true = drive) runs go2_gesture's gesture_teleop on the
Go2 front camera, here on the laptop where the camera arrives:
  drive   hand signs drive the robot on cmd_vel (twist_mux priority 5, below the joystick), only
          while a sign is in view, so tricks are not interrupted
  tricks  hand signs ask trick_node for tricks: thumbs up -> shake a paw, two-hand heart -> heart,
          rock sign -> jump, open palm + "come here" -> 1 m forward
Annotated feed on gesture/image (Foxglove) and in a window when DISPLAY is set (xhost +local:).

trick_node (always) turns a trick name on voice/trick into Unitree sport commands on webrtc_req:
dialog_node sends one when Gemini hears "Roxy, sit down" or "Roxy, dance", `make trick NAME=...`
sends one by hand (tricks package; no jumps or flips).
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription
from launch.conditions import IfCondition, LaunchConfigurationEquals
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import (
    EnvironmentVariable,
    LaunchConfiguration,
    PathJoinSubstitution,
    PythonExpression,
)
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    go2_bridge = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            PathJoinSubstitution([FindPackageShare("go2_robot_sdk"), "launch", "robot.launch.py"])
        ),
        launch_arguments={
            "rviz2": LaunchConfiguration("rviz"),
            "foxglove": LaunchConfiguration("foxglove"),
            "joystick": "false",  # started below, remapped to cmd_vel_joy
            "teleop": "true",  # twist_mux: the driver only listens to its output, cmd_vel_out
            "nav2": "false",
            "slam": "false",
        }.items(),
    )

    # Restarts the driver when odometry stops (a silent WebRTC link); the driver itself runs with
    # respawn, patched into go2_robot_sdk's robot.launch.py by docker/ros/Dockerfile
    go2_watchdog = Node(
        package="deictic_bringup",
        executable="go2_watchdog",
        output="screen",
        parameters=[LaunchConfiguration("robot_config")],
    )

    go2_config = PathJoinSubstitution([FindPackageShare("go2_robot_sdk"), "config"])
    joystick = IfCondition(LaunchConfiguration("joystick"))
    joy = Node(
        package="joy",
        executable="joy_node",
        condition=joystick,
        parameters=[PathJoinSubstitution([go2_config, "joystick.yaml"])],
    )
    teleop = Node(
        package="teleop_twist_joy",
        executable="teleop_node",
        name="go2_teleop_node",  # matches the parameter block in go2's twist_mux.yaml
        condition=joystick,
        # go2's settings, then ours on top: drive only while the enable button is held (roxy.yaml)
        parameters=[PathJoinSubstitution([go2_config, "twist_mux.yaml"]), LaunchConfiguration("robot_config")],
        remappings=[("cmd_vel", "cmd_vel_joy")],  # twist_mux priority 10, above NaVILA
    )

    orbbec_decode = Node(
        package="image_transport",
        executable="republish",
        name="orbbec_decode",
        arguments=["compressed", "raw"],
        remappings=[
            ("in/compressed", "orbbec/color/image_raw/compressed"),
            ("out", "orbbec/color/image_decoded"),
        ],
        condition=IfCondition(LaunchConfiguration("orbbec")),
    )

    stt = IfCondition(LaunchConfiguration("stt"))
    stt_node = Node(
        package="audio_stt",
        executable="stt_node",
        output="screen",
        condition=stt,
        parameters=[LaunchConfiguration("robot_config"), {"mic": LaunchConfiguration("mic")}],
    )
    voice_on = PythonExpression(["'", LaunchConfiguration("voice"), "' == 'true'"])
    wake_router = Node(
        package="audio_stt",
        executable="wake_router",
        output="screen",  # always: typed requests (stt/typed) need it even with stt:=false
        parameters=[LaunchConfiguration("robot_config"), {
            # with voice, dialog_node decides what reaches NaVILA
            "forward_to_navila": PythonExpression(["not ", voice_on]),
        }],
    )

    voice = IfCondition(LaunchConfiguration("voice"))
    dialog_node = Node(
        package="voice",
        executable="dialog_node",
        output="screen",
        condition=voice,
        parameters=[LaunchConfiguration("robot_config"), {"speaker": LaunchConfiguration("speaker")}],
    )
    tts_node = Node(
        package="voice",
        executable="tts_node",
        output="screen",
        # no speaker (the Pi is down): nothing to synthesise for
        condition=IfCondition(PythonExpression([
            "'", LaunchConfiguration("voice"), "' == 'true' and '", LaunchConfiguration("speaker"), "' == 'true'"])),
        parameters=[LaunchConfiguration("robot_config")],
    )

    trick_node = Node(
        package="tricks",
        executable="trick_node",
        output="screen",
        parameters=[LaunchConfiguration("robot_config")],
    )

    # Hand gestures on the Go2 camera -> cmd_vel or tricks (go2_gesture); "true" is drive
    gesture_mode = LaunchConfiguration("gesture")
    gesture = Node(
        package="go2_gesture",
        executable="gesture_teleop.py",
        name="gesture_teleop",
        output="screen",
        condition=IfCondition(PythonExpression(["'", gesture_mode, "' != 'false'"])),
        parameters=[
            PathJoinSubstitution([FindPackageShare("go2_gesture"), "config", "gesture_teleop.yaml"]),
            {"image_topic": LaunchConfiguration("gesture_camera"),
             "mode": PythonExpression(["'drive' if '", gesture_mode, "' == 'true' else '", gesture_mode, "'"])},
        ],
    )

    navila = Node(
        package="navila_node",
        executable="navila_node",
        output="screen",
        condition=LaunchConfigurationEquals("mode", "infer"),
        parameters=[LaunchConfiguration("robot_config"), {
            "server_url": EnvironmentVariable("NAVILA_SERVER_URL", default_value="http://127.0.0.1:8000"),
            "camera_topic": LaunchConfiguration("camera_topic"),
            "enable_motion": LaunchConfiguration("enable_motion"),
            "policy": LaunchConfiguration("policy"),
            "ask": LaunchConfiguration("ask"),
            "detector_url": EnvironmentVariable("DETECTOR_URL", default_value="http://127.0.0.1:5802"),
        }],
    )

    return LaunchDescription([
        DeclareLaunchArgument("mode", default_value="collect", choices=["collect", "infer"]),
        DeclareLaunchArgument("rviz", default_value="false", description="RViz2 (needs a display)"),
        DeclareLaunchArgument("foxglove", default_value="true", description="Foxglove bridge on :8765"),
        DeclareLaunchArgument("joystick", default_value="true", description="joy_node + teleop_twist_joy"),
        DeclareLaunchArgument("robot_config", default_value="/deictic/configs/robots/roxy.yaml",
                              description="Robot parameters (configs/robots/, mounted in the container)"),
        DeclareLaunchArgument("stt", default_value="true",
                              description="Mic speech-to-text + 'Hey Roxy' -> navila/instruction"),
        DeclareLaunchArgument("mic", default_value="dji", choices=["dji", "jack", "builtin"],
                              description="stt: DJI Mic Mini receiver on USB or the audio jack, or "
                                          "this machine's built-in mic"),
        DeclareLaunchArgument("voice", default_value="false",
                              description="Spoken replies: Gemini dialog + TTS on the Pi speaker (GEMINI_API_KEY)"),
        DeclareLaunchArgument("speaker", default_value="true",
                              description="voice: replies go to the Pi speaker; false logs them and keeps the mic live"),
        DeclareLaunchArgument("gesture", default_value="false", choices=["false", "true", "drive", "tricks"],
                              description="Hand signs on gesture_camera (go2_gesture): drive (= true) "
                                          "-> cmd_vel, tricks -> voice/trick"),
        DeclareLaunchArgument("gesture_camera", default_value="camera/image_raw",
                              description="gesture: camera topic (Go2 front camera by default)"),
        DeclareLaunchArgument("orbbec", default_value="true",
                              description="Decode the Pi's Orbbec JPEG stream to orbbec/color/image_decoded"),
        DeclareLaunchArgument("camera_topic", default_value="camera/image_raw",
                              description="infer: RGB topic NaVILA sees (Go2 front camera by default, "
                                          "orbbec/color/image_decoded for the Orbbec)"),
        DeclareLaunchArgument("policy", default_value="navila", choices=["navila", "streamvln"],
                              description="infer: navila (NaVILA server) or streamvln (the trained StreamVLN "
                                          "adapter's policy server, `make demo-gpu POLICY=streamvln`)"),
        DeclareLaunchArgument("ask", default_value="false", choices=["false", "true"],
                              description="infer: two or more objects fit the instruction -> raise a paw and ask "
                                          "'This one?' (YOLO-World at DETECTOR_URL, `make detect-gpu`)"),
        DeclareLaunchArgument("enable_motion", default_value="false",
                              description="infer: actually publish cmd_vel (false = dry run, log only)"),
        GroupAction([go2_bridge]),  # scoped: the include's arguments (joystick:=false) stay inside
        go2_watchdog,
        joy,
        teleop,
        orbbec_decode,
        stt_node,
        wake_router,
        dialog_node,
        tts_node,
        trick_node,
        gesture,
        navila,
    ])
