# Front door for every workflow. `make help` lists the targets.
# Compose stacks = building blocks (ros.yml, navila.yml) + a mode overlay, all resolved
# from the repo root so .env and relative paths work.

SHELL := /bin/bash
.DEFAULT_GOAL := help

COMPOSE := docker compose --project-directory . -f docker/compose
STACK_COLLECT := $(COMPOSE)/ros.yml -f docker/compose/collect.yml
STACK_INFER   := $(COMPOSE)/ros.yml -f docker/compose/navila.yml -f docker/compose/infer.yml
STACK_NAVILA  := $(COMPOSE)/navila.yml
STACK_SITE    := $(COMPOSE)/ros.yml -f docker/compose/infer.yml
STACK_PI      := $(COMPOSE)/pi.yml

# CAMERA=go2|orbbec (.env or the command line) picks what NaVILA and the dashboard see:
#   go2     the Go2's front camera (camera/image_raw); the Orbbec decoder is off, the Pi isn't needed
#   orbbec  the Orbbec on the Pi (orbbec/color/image_decoded)
# Unset: NAVILA_CAMERA_TOPIC from .env, as before. Exported, so it beats .env inside compose.
CAMERA ?= $(shell grep -oP '^CAMERA=\K\S+' .env 2>/dev/null)
ifeq ($(CAMERA),go2)
export NAVILA_CAMERA_TOPIC := camera/image_raw
export ORBBEC := false
export DASHBOARD_CAMERA := camera/image_raw
else ifeq ($(CAMERA),orbbec)
export NAVILA_CAMERA_TOPIC := orbbec/color/image_decoded
export ORBBEC := true
export DASHBOARD_CAMERA := orbbec/color/image_raw/compressed
else ifneq ($(CAMERA),)
$(error CAMERA must be go2 or orbbec, not '$(CAMERA)')
endif

# POLICY=navila|streamvln (.env or the command line) picks the model navila_node drives with:
#   navila     the NaVILA server (default)
#   streamvln  the trained StreamVLN adapter: `make demo-gpu` serves it from the training worktree's conda env,
#              and the laptop's NAVILA_SERVER_URL points at its port (STREAMVLN_PORT, 5801)
envget = $(shell grep -oP '^$(1)=\K\S+' .env 2>/dev/null)
POLICY ?= $(call envget,POLICY)
override POLICY := $(or $(POLICY),navila)
ifneq ($(filter-out navila streamvln,$(POLICY)),)
$(error POLICY must be navila or streamvln, not '$(POLICY)')
endif
export POLICY
# Workstation only (POLICY=streamvln): the trained model, its server code and env; paths from the repo root
STREAMVLN_ADAPTER ?= $(or $(call envget,STREAMVLN_ADAPTER),../runs/streamvln-all-lora)
STREAMVLN_MODEL   ?= $(or $(call envget,STREAMVLN_MODEL),../models/StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world)
STREAMVLN_CODE    ?= $(or $(call envget,STREAMVLN_CODE),../wt-streamvln-train)
STREAMVLN_REPO    ?= $(or $(call envget,STREAMVLN_REPO),../StreamVLN)
# SigLIP's config and weights on disk: the server runs offline and fails without them
SIGLIP_DIR        ?= $(or $(call envget,SIGLIP_DIR),../models/siglip-so400m-patch14-384)
STREAMVLN_PY      ?= $(or $(call envget,STREAMVLN_PY),../miniforge3/envs/streamvln-train/bin/python)
STREAMVLN_GPU     ?= $(or $(call envget,STREAMVLN_GPU),1)
STREAMVLN_PORT    ?= $(or $(call envget,STREAMVLN_PORT),5801)
STREAMVLN_BITS    ?= $(or $(call envget,STREAMVLN_BITS),4)
# Workstation only: YOLO-World for "This one?" (ASK=true, docs/runbooks/ask-which-one.md)
DETECT_VENV    ?= $(or $(call envget,DETECT_VENV),../yoloworld-venv)
DETECT_WEIGHTS ?= $(or $(call envget,DETECT_WEIGHTS),../models/yolo-world/yolov8x-worldv2.pt)
DETECT_GPU     ?= $(or $(call envget,DETECT_GPU),1)
DETECT_PORT    ?= $(or $(call envget,DETECT_PORT),5802)

.PHONY: help setup build build-ros build-navila collect infer navila-server down ros-shell \
        instruct navila-stop robot-stop trick calibrate stt-echo say voice-preset \
        demo-gpu demo-site navila-health build-pi pi-volume pi-up pi-down pi-logs pi-shell \
        detect-setup detect-gpu detect-health dashboard navila-probe bag2ep export train-submit mic-check

help: ## List targets
	@grep -hE '^[a-zA-Z0-9_-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

# --- setup -------------------------------------------------------------------
setup: .env ## Fetch submodules, create .env from the example, build all x86 images
	git submodule update --init --recursive
	$(MAKE) build

.env:
	cp .env.example $@
	@echo "Created .env: fill in GO2_IP, GO2_AES_KEY and DDS_IFACE"

build: build-ros build-navila ## Build all x86 images

build-ros: ## Build the ROS image (Humble + go2_ros2_sdk + ros_ws)
	$(STACK_COLLECT) build bringup

build-navila: ## Build the NaVILA CUDA image
	$(STACK_NAVILA) build navila_server

# --- run ---------------------------------------------------------------------
collect: mic-check ## Collection stack: Go2 bridge + teleop (Ctrl-C to stop)
	$(STACK_COLLECT) up

infer: mic-check ## Inference stack: Go2 bridge + teleop + NaVILA (dry run; MOTION=1 to move)
	@mkdir -p data/voice  # the dashboard keeps Roxy's voice here (yours, not root's)
	NAVILA_MOTION=$(if $(MOTION),true,false) $(STACK_INFER) up

instruct: ## Send NaVILA an instruction while `make infer` runs: TEXT="walk to the door"
	@test -n "$(TEXT)" || { echo 'usage: make instruct TEXT="walk to the door and stop"'; exit 1; }
	$(STACK_INFER) exec bringup /entrypoint.sh ros2 topic pub --once -w 1 \
		/navila/instruction std_msgs/msg/String "{data: \"$(TEXT)\"}"

navila-stop: ## End the NaVILA episode and hold still
	$(STACK_INFER) exec bringup /entrypoint.sh ros2 topic pub --once -w 1 \
		/navila/instruction std_msgs/msg/String "{data: stop}"

navila-server: ## NaVILA server alone (GPU machine, e.g. remote demos)
	$(STACK_NAVILA) up

down: ## Stop every stack
	$(STACK_INFER) down --remove-orphans

ros-shell: ## Shell in the ROS image, on the host network (ros2 topic list, ...)
	$(STACK_COLLECT) run --rm bringup bash

robot-stop: ## Send the robot Unitree's StopMove directly (any running stack)
	$(STACK_INFER) exec bringup /entrypoint.sh ros2 topic pub --once -w 1 /webrtc_req \
		go2_interfaces/msg/WebRtcReq "{topic: 'rt/api/sport/request', api_id: 1003, parameter: '', priority: 1}"

trick: ## Make Roxy do a trick (any running stack): NAME=sit|stand_up|hello|dance|... (ros_ws/src/tricks)
	@test -n "$(NAME)" || { echo 'usage: make trick NAME=sit   (names: ros_ws/src/tricks/tricks/catalog.py)'; exit 1; }
	$(STACK_COLLECT) exec bringup /entrypoint.sh ros2 topic pub --once -w 1 \
		/voice/trick std_msgs/msg/String "{data: $(NAME)}"

calibrate: ## Measure the robot's real turn rates (with `make collect`; FORWARD=1 also walks)
	$(STACK_COLLECT) exec bringup /entrypoint.sh ros2 run navila_node calibrate_motion \
		--ros-args -p forward:=$(if $(FORWARD),true,false)

# The laptop's jack and built-in mic are one sound card (PCH, CS8409): it records from the jack only
# while it detects a mic plugged in there ('Mic Jack' on), which needs a TRRS plug (3 rings).
# The DJI receiver's camera cable is TRS (2 rings): the laptop sees headphones and keeps its own mic.
mic-check: ## Which mic speech-to-text will hear (MIC=dji|jack|builtin; runs before every stack)
	@mic=$${MIC:-$$(grep -oP '^MIC=\K\S+' .env 2>/dev/null)}; mic=$${mic:-dji}; \
	jack=$$(amixer -c PCH cget iface=CARD,name='Mic Jack' 2>/dev/null | grep -oP ': values=\K\w+'); \
	case $$mic in \
	dji) if arecord -l 2>/dev/null | grep -qi 'MINI'; then echo "Mic: DJI receiver on USB"; \
	     else echo "Mic: MIC=dji but no DJI receiver on USB. On the audio jack? Set MIC=jack in .env."; \
	          echo "     Until then speech-to-text uses the default mic (the laptop's)."; fi ;; \
	jack) if [ "$$jack" = on ]; then amixer -q -c PCH sset Mic 0dB 2>/dev/null; \
	      echo "Mic: DJI receiver on the audio jack (the laptop detects a mic there)"; \
	      else echo "Mic: MIC=jack but the laptop detects no mic in the jack$${jack:+ (Mic Jack: $$jack)}:"; \
	           echo "     the DJI cable is TRS (2 rings), so the laptop sees headphones. Use a TRS-to-TRRS"; \
	           echo "     cable or adapter (3 rings), or the receiver's USB-C (MIC=dji)."; \
	           echo "     Until then speech-to-text hears the laptop's built-in mic."; fi ;; \
	builtin) echo "Mic: the laptop's built-in mic" ;; \
	*) echo "MIC must be dji, jack or builtin, not '$$mic'"; exit 1 ;; \
	esac

stt-echo: ## Print what the mic hears (stt/transcript) while collect / infer runs
	$(STACK_COLLECT) exec bringup /entrypoint.sh ros2 topic echo /stt/transcript std_msgs/msg/String

say: ## Make Roxy speak through the Pi speaker (VOICE=true): TEXT="Ruh-roh, hello!"
	@test -n "$(TEXT)" || { echo 'usage: make say TEXT="Ruh-roh, hello!"'; exit 1; }
	$(STACK_COLLECT) exec bringup /entrypoint.sh ros2 topic pub --once -w 1 \
		/voice/say std_msgs/msg/String "{data: \"$(TEXT)\"}"

voice-preset: ## Switch Roxy's voice while it runs (VOICE=true): PRESET=scooby|robot|poppy-bright|... (or the dashboard's Voice tab)
	@test -n "$(PRESET)" || { echo 'usage: make voice-preset PRESET=robot   (names: ros_ws/src/voice/voice/voice_library.py)'; exit 1; }
	$(STACK_COLLECT) exec bringup /entrypoint.sh ros2 param set /tts_node voice_preset $(PRESET)

# --- live demo: venue laptop + remote GPU (docs/runbooks/live-demo.md) -------
demo-gpu: ## Live demo, workstation: NaVILA server (POLICY=streamvln: the trained StreamVLN) for the venue laptop, over Tailscale
ifeq ($(POLICY),streamvln)
	@for f in $(STREAMVLN_ADAPTER)/adapter_config.json $(STREAMVLN_MODEL)/config.json $(STREAMVLN_REPO)/streamvln \
	          $(STREAMVLN_CODE)/training/streamvln/policy_server_fp16.py $(STREAMVLN_PY); do \
		test -e "$$f" || { echo "missing: $$f (set STREAMVLN_* in .env)"; exit 1; }; done
	@ip=$$(tailscale ip -4 2>/dev/null | head -1); \
	echo "Serving $(STREAMVLN_ADAPTER) on GPU $(STREAMVLN_GPU), port $(STREAMVLN_PORT): ready at '[server] ready'"; \
	echo "On the laptop, in .env: POLICY=streamvln and NAVILA_SERVER_URL=http://$${ip:-TAILSCALE_IP}:$(STREAMVLN_PORT)"
	CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=$(STREAMVLN_GPU) PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 \
	STREAMVLN_DIR=$(abspath $(STREAMVLN_REPO)) SIGLIP_DIR=$(abspath $(SIGLIP_DIR)) \
	$(STREAMVLN_PY) -u scripts/streamvln_server.py $(STREAMVLN_CODE)/training/streamvln/policy_server_fp16.py \
		--port $(STREAMVLN_PORT) --model $(abspath $(STREAMVLN_MODEL)) --adapter $(abspath $(STREAMVLN_ADAPTER)) \
		--bits $(STREAMVLN_BITS) --precision fp16 --attn sdpa
else
	@ip=$$(tailscale ip -4 2>/dev/null | head -1); port=$$(grep -oP '^NAVILA_PORT=\K[0-9]+' .env 2>/dev/null || echo 8000); \
	echo "On the laptop, in .env: NAVILA_SERVER_URL=http://$${ip:-TAILSCALE_IP}:$$port"
	$(STACK_NAVILA) up
endif

detect-setup: ## Workstation, once: YOLO-World's env (borrows torch from STREAMVLN_PY's, which stays as it is) and weights
	$(STREAMVLN_PY) -m venv --system-site-packages $(DETECT_VENV)
	$(DETECT_VENV)/bin/python -m pip install --no-deps ultralytics==8.4.240 git+https://github.com/ultralytics/CLIP.git
	@mkdir -p $(dir $(DETECT_WEIGHTS))
	test -s $(DETECT_WEIGHTS) || curl -fL -o $(DETECT_WEIGHTS) \
		https://github.com/ultralytics/assets/releases/download/v8.4.0/$(notdir $(DETECT_WEIGHTS))

detect-gpu: ## Live demo, workstation: YOLO-World for "This one?" (ASK=true on the laptop), next to demo-gpu
	@for f in $(DETECT_VENV)/bin/python $(DETECT_WEIGHTS); do \
		test -e "$$f" || { echo "missing: $$f (make detect-setup)"; exit 1; }; done
	@ip=$$(tailscale ip -4 2>/dev/null | head -1); \
	echo "On the laptop, in .env: ASK=true and DETECTOR_URL=http://$${ip:-TAILSCALE_IP}:$(DETECT_PORT)"
	CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=$(DETECT_GPU) PYTHONNOUSERSITE=1 \
	$(DETECT_VENV)/bin/python -u scripts/yoloworld_server.py --weights $(DETECT_WEIGHTS) --port $(DETECT_PORT)

detect-health: ## Check the YOLO-World server answers at DETECTOR_URL (run on the laptop)
	@url=$$(grep -oP '^DETECTOR_URL=\K\S+' .env); \
	curl -fsS --max-time 5 "$$url/health" && echo "  <- detector OK at $$url" \
		|| { echo "detector not reachable at '$$url' (make detect-gpu running? Tailscale, or the SSH tunnel for its port?)"; exit 1; }

demo-site: mic-check ## Live demo, venue laptop: Go2 bridge, joystick, mic + voice, NaVILA via the workstation (MOTION=1 to move)
	@# A local URL is fine through an SSH tunnel (ssh -N -L 8000:127.0.0.1:8000 <server>), as long as it answers
	@url=$$(grep -oP '^NAVILA_SERVER_URL=\K\S+' .env); \
	if echo "$$url" | grep -qE '^http://(127\.0\.0\.1|localhost)' && ! curl -fsS --max-time 5 "$$url/health" >/dev/null; then \
		echo "NAVILA_SERVER_URL ($$url) points at this machine and nothing answers there:"; \
		echo "  open the SSH tunnel to the GPU server, or set the workstation's URL (make demo-gpu prints it)"; exit 1; fi
	@echo "Policy: $(POLICY)   Dashboard: http://localhost:$$(grep -oP '^DASHBOARD_PORT=\K[0-9]+' .env 2>/dev/null || echo 8080)"
	@mkdir -p data/voice  # the dashboard keeps Roxy's voice here (yours, not root's)
	NAVILA_MOTION=$(if $(MOTION),true,false) $(STACK_SITE) up

navila-probe: ## Which camera view makes NaVILA go forward? Asks it about the live frame many ways (nothing moves)
	@mkdir -p data/probe
	$(STACK_SITE) run --rm --no-deps -T -u $$(id -u):$$(id -g) -e HOME=/tmp \
		-v $(CURDIR)/scripts:/deictic/scripts:ro -v $(CURDIR)/data:/deictic/data \
		bringup python3 /deictic/scripts/navila_probe.py

dashboard: ## Live dashboard on its own, next to a running stack (http://localhost:8080; MOTION=1 if it moves)
	@mkdir -p data/voice  # the dashboard keeps Roxy's voice here (yours, not root's)
	NAVILA_MOTION=$(if $(MOTION),true,false) $(STACK_SITE) up -d dashboard
	@echo "Dashboard: http://localhost:$$(grep -oP '^DASHBOARD_PORT=\K[0-9]+' .env 2>/dev/null || echo 8080)"

navila-health: ## Check the policy server (NaVILA or StreamVLN) answers at NAVILA_SERVER_URL (run on the laptop)
	@url=$$(grep -oP '^NAVILA_SERVER_URL=\K\S+' .env); \
	curl -fsS --max-time 5 "$$url/health" && echo "  <- NaVILA server OK at $$url" \
		|| { echo "NaVILA server not reachable at $$url (server running? Tailscale up on both, or the SSH tunnel open?)"; exit 1; }

# --- Pi (run these on the Pi; robot/pi/README.md) ------------------------------
build-pi: ## On the Pi: build the Pi image (arm64 Humble + Orbbec driver)
	$(STACK_PI) build pi

pi-up: ## On the Pi: start the Orbbec camera in the background (comes back after a reboot)
	$(STACK_PI) up -d
	@echo "Camera starting: make pi-logs to follow it"

pi-down: ## On the Pi: stop the camera container
	$(STACK_PI) down

pi-logs: ## On the Pi: follow the camera container's logs
	$(STACK_PI) logs -f pi

pi-volume: ## On the Pi: speaker boost in dB past the card's max, while it runs: GAIN=8 (lasting: roxy.yaml)
	@test -n "$(GAIN)" || { echo 'usage: make pi-volume GAIN=8   (0 = no boost; ~12+ distorts)'; exit 1; }
	amixer -q -c Device sset Speaker 100% unmute
	$(STACK_PI) exec pi /entrypoint.sh ros2 param set /speaker_node gain_db $$(printf '%.1f' $(GAIN))

pi-shell: ## On the Pi: shell in the running camera container (ros2 topic hz ...)
	$(STACK_PI) exec pi /entrypoint.sh bash

# --- not implemented yet (build order in README) -----------------------------
bag2ep: ## [step 5] Bag -> canonical episodes (BAG=...)
	@echo "bag2ep: not implemented yet (build step 5)"; exit 1

export: ## [step 8] Episodes -> NaVILA training format
	@echo "export: not implemented yet (build step 8)"; exit 1

train-submit: ## [step 9] Submit LoRA training (TARGET=aberdeen|sg)
	@echo "train-submit: not implemented yet (build step 9)"; exit 1
