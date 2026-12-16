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
STACK_NAV     := $(COMPOSE)/pi-nav.yml

# The recorder container runs as you, so recorded sessions in DATA_DIR are not root's
export HOST_UID := $(shell id -u)
export HOST_GID := $(shell id -g)
DATA_DIR := $(or $(shell grep -oP '^DATA_DIR=\K\S+' .env 2>/dev/null),./data)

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

.PHONY: help setup build build-ros build-navila collect infer navila-server down ros-shell \
        instruct navila-stop robot-stop trick calibrate stt-echo say voice-preset \
        demo-gpu demo-site navila-health build-pi pi-volume pi-up pi-down pi-logs pi-shell \
        logs preview orbbec-view dashboard navila-probe rxr-replay mic-check \
        nav-setup nav-ssh-setup nav-find-go2 nav-up nav-down nav-logs \
        bag2ep export train-submit train-setup train train-eval \
        streamvln-setup streamvln-habitat synth-setup synth-assets synth-episode synth-plan synth-run synth-pause synth-summary \
        injection-models injection-augment injection-test \
        injection-annotate injection-data injection-check injection-train injection-eval injection-report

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
collect: mic-check ## Collect data: starts bringup (Go2, mic) if needed, then the terminal recorder, one bag per episode
	@mkdir -p $(DATA_DIR)/sessions
	$(STACK_COLLECT) up -d bringup
	$(STACK_COLLECT) run --rm recorder

logs: ## Follow the bringup logs (Go2 bridge, STT) while `make collect` runs, in a second terminal
	$(STACK_COLLECT) logs -f --tail 50 bringup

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

orbbec-view: ## Watch the Pi's Orbbec colour feed in a browser, with its FOV (http://localhost:8090; PORT=...)
	$(STACK_COLLECT) run --rm --no-deps -v $(CURDIR)/scripts:/deictic/scripts:ro bringup \
		python3 /deictic/scripts/orbbec_view.py --port $(or $(PORT),8090)

# --- data collection (docs/collection_protocol.md) -----------------------------
preview: ## Look inside a session's episode bags: video, odom path, driving summary, topics (SESSION=..., default: last recorded)
	@s="$(SESSION)"; [ -n "$$s" ] || s=$$(ls -1t $(DATA_DIR)/sessions 2>/dev/null | head -1); \
	test -n "$$s" || { echo "no sessions in $(DATA_DIR)/sessions"; exit 1; }; \
	$(STACK_COLLECT) run --rm --no-deps -T recorder python3 /deictic/data_pipeline/validate/preview.py \
		/deictic/data/sessions/$$s \
	&& echo "open $(DATA_DIR)/sessions/$$s/preview/index.html" \
	&& (xdg-open "$(DATA_DIR)/sessions/$$s/preview/index.html" >/dev/null 2>&1 &)

# --- fine-tuning data (docs/finetune_plan.md) -----------------------------------
# Runs on the host, in an env with data_pipeline/export/requirements.txt:
#   conda create -n deictic_export python=3.10 && pip install -r data_pipeline/export/requirements.txt
# ROS's PYTHONPATH and ~/.local are kept out so they can't shadow the env's packages.
EXPORT_PY ?= $(firstword $(wildcard $(HOME)/miniconda3/envs/deictic_export/bin/python) python3)

rxr-replay: ## English-only RxR replay data from the local RxR copy -> DATA_DIR/navila_mix (ARGS="--replay 100 --eval 50 --languages en")
	PYTHONPATH= PYTHONNOUSERSITE=1 $(EXPORT_PY) -m data_pipeline.export.rxr_replay $(ARGS)

export: ## Episodes -> NaVILA training format in DATA_DIR/navila_mix/deictic (SESSION=S1-R1, ARGS="--eval-fraction 0.2")
	@test -n "$(SESSION)" || { echo 'usage: make export SESSION=S1-R1'; exit 1; }
	@d=$$(ls -d $(DATA_DIR)/sessions/$(SESSION) $(DATA_DIR)/$(SESSION) 2>/dev/null | head -1); \
	test -n "$$d" || { echo "no session $(SESSION) in $(DATA_DIR)/sessions or $(DATA_DIR)"; exit 1; }; \
	PYTHONPATH= PYTHONNOUSERSITE=1 $(EXPORT_PY) -m data_pipeline.export.deictic_export $$d $(ARGS)

# --- gesture injection study (docs/injection_study.md) ----------------------------
MP_MODELS := https://storage.googleapis.com/mediapipe-models
injection-models: ## MediaPipe heavy pose + hand models -> models/mediapipe/ (once)
	mkdir -p models/mediapipe
	curl -fL -o models/mediapipe/pose_landmarker_heavy.task \
		$(MP_MODELS)/pose_landmarker/pose_landmarker_heavy/float16/latest/pose_landmarker_heavy.task
	curl -fL -o models/mediapipe/hand_landmarker.task \
		$(MP_MODELS)/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task

injection-augment: ## navila_mix/deictic -> deictic_<method>/ for every method, + injection_sheet.jpg (ARGS="--methods give_ray")
	PYTHONPATH= PYTHONNOUSERSITE=1 $(EXPORT_PY) -m data_pipeline.injection.augment --sheet 10 $(ARGS)

injection-test: ## Unit tests of the injection geometry and text (no MediaPipe, no data)
	PYTHONPATH= PYTHONNOUSERSITE=1 $(EXPORT_PY) -m pytest tests/test_injection.py -q

injection-annotate: ## Annotation sheets data/annotations/<session>.csv + navila_mix/annotate_<session>.html
	PYTHONPATH= PYTHONNOUSERSITE=1 $(EXPORT_PY) -m data_pipeline.injection.annotate \
		--shot-list docs/deictic_collection_plan.xlsx $(ARGS)

# Workstation, everything the study trains on, from a list of sessions. Add sessions and run it again.
#   make injection-data SESSIONS="S1-R1 S2-R1 S3-R1" DEPTH_SESSIONS="S2-R1 S3-R1" [EVAL_SESSIONS="S3-R1"]
# EVAL_SESSIONS holds those sessions out whole as eval (an unseen room); without it eval is a random share.
MIX_DIR = $(DATA_DIR)/navila_mix
injection-data: ## Export SESSIONS, English RxR, every method (+ RGB-D sets from DEPTH_SESSIONS), sheets, tar
	@test -n "$(SESSIONS)" || { echo 'usage: make injection-data SESSIONS="S1-R1 S2-R1" [DEPTH_SESSIONS="S2-R1"]'; exit 1; }
	@dirs=""; for s in $(SESSIONS); do d=$$(ls -d $(DATA_DIR)/sessions/$$s $(DATA_DIR)/$$s 2>/dev/null | head -1); \
		test -n "$$d" || { echo "no session $$s"; exit 1; }; dirs="$$dirs $$d"; done; \
	PYTHONPATH= PYTHONNOUSERSITE=1 $(EXPORT_PY) -m data_pipeline.export.deictic_export $$dirs \
		$(if $(strip $(EVAL_SESSIONS)),--eval-sessions "$(EVAL_SESSIONS)")
	@PYTHONPATH= PYTHONNOUSERSITE=1 $(EXPORT_PY) -c "import json,sys; r=json.load(open('$(MIX_DIR)/rxr_report.json')); \
		sys.exit(r.get('languages kept') != ['en'])" 2>/dev/null || $(MAKE) rxr-replay
	PYTHONPATH= PYTHONNOUSERSITE=1 $(EXPORT_PY) -m data_pipeline.injection.augment --sheet 10
ifneq ($(strip $(DEPTH_SESSIONS)),)
	@dirs=""; for s in $(DEPTH_SESSIONS); do d=$$(ls -d $(DATA_DIR)/sessions/$$s $(DATA_DIR)/$$s 2>/dev/null | head -1); \
		dirs="$$dirs $$d"; done; \
	PYTHONPATH= PYTHONNOUSERSITE=1 $(EXPORT_PY) -m data_pipeline.export.deictic_export $$dirs --out $(MIX_DIR)/deictic_depth
	PYTHONPATH= PYTHONNOUSERSITE=1 $(EXPORT_PY) -m data_pipeline.injection.augment --src deictic_depth \
		--methods eye_tip_2d,eye_tip_rgbd
endif
	$(MAKE) injection-annotate
	cd $(MIX_DIR) && tar -cf ../injection_mix.tar deictic deictic_* rxr rxr_replay.json rxr_eval.json \
		rxr_report.json injection_summary.json injection_analysis.json
	@echo "-> $(DATA_DIR)/injection_mix.tar: copy to aberdeen, untar into data/navila_mix, then make injection-train"

# Aberdeen: the study's training and evaluation (training/jobs/injection.sh; METHODS=, SEEDS=, SRC=, PREFIX=)
injection-check: ## On aberdeen: the method sets are comparable and RxR is English-only
	MIX=$(abspath $(DATA_DIR))/navila_mix bash training/jobs/injection.sh check
injection-train: ## On aberdeen: every method x SEEDS (default 0), skipping finished runs
	MIX=$(abspath $(DATA_DIR))/navila_mix bash training/jobs/injection.sh train
injection-eval: ## On aberdeen: base zero-shot per method + every adapter on its own input + RxR
	MIX=$(abspath $(DATA_DIR))/navila_mix bash training/jobs/injection.sh eval
injection-report: ## On aberdeen: the comparison -> ../runs/$(or $(PREFIX),inj)-report/report.md, top2.txt
	MIX=$(abspath $(DATA_DIR))/navila_mix bash training/jobs/injection.sh report

# --- training on aberdeen, the ENTC server (docs/finetune_plan.md) ---------------
# No Docker or root there: everything goes next to this repo (miniforge3/, NaVILA/, models/, runs/).
# Without make, run the two scripts directly.
train-setup: ## On aberdeen: one-time setup next to the repo (Miniforge env, NaVILA fork, base model)
	bash training/envs/aberdeen_setup.sh

train: ## On aberdeen: LoRA fine-tuning on DATA_DIR/navila_mix (CHECK=1 data check, SMOKE=1 20 steps; RUN=, EPOCHS=, GPUS=)
	MIX=$(abspath $(DATA_DIR))/navila_mix bash training/jobs/aberdeen_lora.sh

train-eval: ## On aberdeen: base model vs the adapter -> the run folder's eval/ (RUN=, GPU=, ARGS="--limit 2")
	MIX=$(abspath $(DATA_DIR))/navila_mix bash training/jobs/aberdeen_eval.sh

# --- live demo: venue laptop + remote GPU (docs/runbooks/live-demo.md) -------
demo-gpu: ## Live demo, workstation: NaVILA server for the venue laptop, over Tailscale
	@ip=$$(tailscale ip -4 2>/dev/null | head -1); port=$$(grep -oP '^NAVILA_PORT=\K[0-9]+' .env 2>/dev/null || echo 8000); \
	echo "On the laptop, in .env: NAVILA_SERVER_URL=http://$${ip:-TAILSCALE_IP}:$$port"
	$(STACK_NAVILA) up

demo-site: mic-check ## Live demo, venue laptop: Go2 bridge, joystick, mic + voice, NaVILA via the workstation (MOTION=1 to move)
	@# A local URL is fine through an SSH tunnel (ssh -N -L 8000:127.0.0.1:8000 <server>), as long as it answers
	@url=$$(grep -oP '^NAVILA_SERVER_URL=\K\S+' .env); \
	if echo "$$url" | grep -qE '^http://(127\.0\.0\.1|localhost)' && ! curl -fsS --max-time 5 "$$url/health" >/dev/null; then \
		echo "NAVILA_SERVER_URL ($$url) points at this machine and nothing answers there:"; \
		echo "  open the SSH tunnel to the GPU server, or set the workstation's URL (make demo-gpu prints it)"; exit 1; fi
	@echo "Dashboard: http://localhost:$$(grep -oP '^DASHBOARD_PORT=\K[0-9]+' .env 2>/dev/null || echo 8080)"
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

navila-health: ## Check the NaVILA server answers at NAVILA_SERVER_URL (run on the laptop)
	@url=$$(grep -oP '^NAVILA_SERVER_URL=\K\S+' .env); \
	curl -fsS --max-time 5 "$$url/health" && echo "  <- NaVILA server OK at $$url" \
		|| { echo "NaVILA server not reachable at $$url (server running? Tailscale up on both, or the SSH tunnel open?)"; exit 1; }

# --- StreamVLN (eval/streamvln; conda env, not Docker) --------------------------
STREAMVLN_PY = $(shell conda info --base 2>/dev/null)/envs/$(or $(STREAMVLN_ENV),streamvln)/bin/python
SPLIT ?= val_seen_17DRP
QUANT ?= 8bit

streamvln-setup: ## StreamVLN: conda env + Habitat 0.2.4, upstream clone, real-world checkpoint (~16 GB), free MP3D scene
	bash eval/streamvln/setup_env.sh

streamvln-habitat: ## StreamVLN in Habitat R2R: SPLIT=val_seen_17DRP|train_17DRP QUANT=8bit|4bit|bf16 VIDEO=1 FRESH=1 ARGS="..."
	PYTHONNOUSERSITE=1 $(STREAMVLN_PY) eval/streamvln/habitat_eval.py --split $(SPLIT) --quant $(QUANT) \
		$(if $(VIDEO),--save_video) $(if $(FRESH),--fresh) $(ARGS)

# --- Synthetic pointing episodes (data_pipeline/synthetic; Isaac Sim 5.1 + Isaac Lab, conda env) ---------
SYNTH_ENV ?= env_isaaclab
ISAACLAB_DIR ?= $(HOME)/IsaacLab
SYNTH_DATA_DIR := $(or $(DATA_DIR),$(shell grep -oP '^DATA_DIR=\K\S+' .env 2>/dev/null),./data)
SYNTH_OUT ?= $(SYNTH_DATA_DIR)/synthetic/SYN-v1
SYNTH_PY = $$(conda info --base)/envs/$(SYNTH_ENV)/bin/python
SYNTH_ISAAC = source $$(conda info --base)/etc/profile.d/conda.sh && conda activate $(SYNTH_ENV) && \
	$(ISAACLAB_DIR)/isaaclab.sh -p

synth-setup: ## Synthetic data: the bag writer's pure-Python deps (mcap) into data_pipeline/synthetic/.deps
	$(SYNTH_PY) -m pip install --no-user --target data_pipeline/synthetic/.deps mcap mcap-ros2-support

synth-assets: ## Synthetic data, once: props (Poly Haven + NVIDIA) + MP3D scan -> USD, catalog; storey caches
	$(SYNTH_ISAAC) data_pipeline/synthetic/prepare_assets.py
	$(SYNTH_PY) data_pipeline/synthetic/scene_prep.py

synth-episode: ## One episode in the GUI: CATEGORY=core|long_horizon|ambiguity|no_pointing ENV= SEED= | SPEC=spec.json; HEADLESS=1
	$(SYNTH_ISAAC) data_pipeline/synthetic/run_episode.py $(if $(SPEC),--spec $(SPEC)) \
		$(if $(CATEGORY),--category $(CATEGORY)) $(if $(ENV),--env $(ENV)) --seed $(or $(SEED),0) \
		$(if $(HEADLESS),--headless,--realtime --keep_open) $(ARGS)

synth-plan: ## Plan the dataset (all specs, chunks) into SYNTH_OUT (SCALE=1.0 = the sim targets, ~6,300 episodes)
	$(SYNTH_PY) data_pipeline/synthetic/generate.py plan --out $(SYNTH_OUT) --scale $(or $(SCALE),1.0)

synth-run: ## Generate the planned episodes headless, resumable (WORKERS=2); keeps the machine awake while it runs
	systemd-inhibit --what=sleep:idle --why="synthetic data generation" \
		$(SYNTH_PY) data_pipeline/synthetic/generate.py run --out $(SYNTH_OUT) --workers $(or $(WORKERS),2)

synth-pause: ## Pause synth-run: each worker finishes its current episode and exits (resume: make synth-run)
	touch $(SYNTH_OUT)/PAUSE
	@echo "pausing: workers stop after their current episode (~1 min); watch: nvidia-smi"

synth-summary: ## Counts + README of the synthetic dataset (SYNTH_OUT)
	$(SYNTH_PY) data_pipeline/synthetic/generate.py summary --out $(SYNTH_OUT)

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

# --- StreamVLN on the Pi alone, no laptop (docs/runbooks/pi-streamvln.md) --------
nav-setup: NaVila/NaVILA ## On the Pi, once: fetch the controller from the NaVILA fork, build the image
	$(STACK_NAV) build nav

NaVila/NaVILA:  # only navila_go2/common is needed on the Pi
	git clone -q --depth 1 --filter=blob:none --sparse git@github.com:silveradium/NaVILA.git $@
	git -C $@ sparse-checkout set --no-cone /navila_go2/__init__.py /navila_go2/common/

nav-ssh-setup: ## On the Pi, once: let the Pi log in to the GPU server (GPU_SSH in .env; asks for your password there)
	@set -a; . ./.env; set +a; test -n "$$GPU_SSH" || { echo "set GPU_SSH=user@host in .env first"; exit 1; }; \
	ssh-copy-id -i ~/.ssh/id_ed25519.pub -p "$${GPU_SSH_PORT:-22}" $${GPU_SSH_JUMP:+-o ProxyJump=$$GPU_SSH_JUMP} "$$GPU_SSH"

nav-find-go2: ## On the Pi: look for the Go2 on this Wi-Fi and print its IP
	@python3 scripts/pi_nav/find_go2.py

nav-up: ## On the Pi: camera, Go2, StreamVLN tunnel and control page (stops the data collection containers)
	@test -z "$$(docker ps -q -f label=com.docker.compose.project=deictic -f label=com.docker.compose.service=recorder)" \
		|| { echo "a recording session is open: quit the recorder first"; exit 1; }
	@# the camera and the Go2 take one client each
	@ids=$$(docker ps -q -f label=com.docker.compose.project=deictic); test -z "$$ids" || docker stop $$ids
	$(STACK_NAV) up -d
	@echo "Control page: http://$$(hostname -I | cut -d' ' -f1):$$(grep -oP '^NAV_WEB_PORT=\K[0-9]+' .env || echo 8080)  (starts as a dry run)"

nav-down: ## On the Pi: stop the StreamVLN stack (data collection again: make pi-collect in its folder)
	$(STACK_NAV) down

nav-logs: ## On the Pi: follow the stack's logs (S=go2|nav|tunnel|camera|web for one)
	$(STACK_NAV) logs -f --tail 50 $(S)

# --- not implemented yet (build order in README) -----------------------------
bag2ep: ## [step 5] Bag -> canonical episodes (BAG=...)
	@echo "bag2ep: not implemented yet (build step 5)"; exit 1

