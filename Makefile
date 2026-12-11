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

# The recorder container runs as you, so recorded sessions in DATA_DIR are not root's
export HOST_UID := $(shell id -u)
export HOST_GID := $(shell id -g)
DATA_DIR := $(or $(shell grep -oP '^DATA_DIR=\K\S+' .env 2>/dev/null),./data)

.PHONY: help setup build build-ros build-navila collect infer navila-server down ros-shell \
        instruct navila-stop robot-stop calibrate stt-echo say voice-preset \
        demo-gpu demo-site navila-health build-pi pi-up pi-down pi-logs pi-shell \
        logs preview orbbec-view rxr-replay \
        demo-site demo-gpu bag2ep export train-setup train train-eval \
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
collect: ## Collect data: starts bringup (Go2, mic) if needed, then the terminal recorder, one bag per episode
	@mkdir -p $(DATA_DIR)/sessions
	$(STACK_COLLECT) up -d bringup
	$(STACK_COLLECT) run --rm recorder

logs: ## Follow the bringup logs (Go2 bridge, STT) while `make collect` runs, in a second terminal
	$(STACK_COLLECT) logs -f --tail 50 bringup

infer: ## Inference stack: Go2 bridge + teleop + NaVILA (dry run; MOTION=1 to move)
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

calibrate: ## Measure the robot's real turn rates (with `make collect`; FORWARD=1 also walks)
	$(STACK_COLLECT) exec bringup /entrypoint.sh ros2 run navila_node calibrate_motion \
		--ros-args -p forward:=$(if $(FORWARD),true,false)

stt-echo: ## Print what the mic hears (stt/transcript) while collect / infer runs
	$(STACK_COLLECT) exec bringup /entrypoint.sh ros2 topic echo /stt/transcript std_msgs/msg/String

say: ## Make Roxy speak through the Pi speaker (VOICE=true): TEXT="Ruh-roh, hello!"
	@test -n "$(TEXT)" || { echo 'usage: make say TEXT="Ruh-roh, hello!"'; exit 1; }
	$(STACK_COLLECT) exec bringup /entrypoint.sh ros2 topic pub --once -w 1 \
		/voice/say std_msgs/msg/String "{data: \"$(TEXT)\"}"

voice-preset: ## Switch Roxy's voice while it runs (VOICE=true): PRESET=scooby|robot
	@test -n "$(PRESET)" || { echo 'usage: make voice-preset PRESET=robot'; exit 1; }
	$(STACK_COLLECT) exec bringup /entrypoint.sh ros2 param set /tts_node voice_preset $(PRESET)

orbbec-view: ## Watch the Pi's Orbbec colour feed in a browser, with its FOV (http://localhost:8090; PORT=...)
	$(STACK_COLLECT) run --rm --no-deps -v $(CURDIR)/scripts:/deictic/scripts:ro bringup \
		python3 /deictic/scripts/orbbec_view.py --port $(or $(PORT),8090)

# --- data collection (docs/collection_protocol.md) -----------------------------
preview: ## Look inside a session's episode bags: video, odom path, driving summary, topics (SESSION=..., default latest)
	@s="$(SESSION)"; [ -n "$$s" ] || s=$$(ls -1 $(DATA_DIR)/sessions 2>/dev/null | tail -1); \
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

demo-site: ## Live demo, venue laptop: Go2 bridge, joystick, mic + voice, NaVILA via the workstation (MOTION=1 to move)
	@grep -qE '^NAVILA_SERVER_URL=http://(127\.0\.0\.1|localhost)' .env \
		&& { echo "NAVILA_SERVER_URL in .env points at this machine: set it to the workstation (make demo-gpu prints it)"; exit 1; } || true
	NAVILA_MOTION=$(if $(MOTION),true,false) $(STACK_SITE) up

navila-health: ## Check the NaVILA server answers at NAVILA_SERVER_URL (run on the laptop)
	@url=$$(grep -oP '^NAVILA_SERVER_URL=\K\S+' .env); \
	curl -fsS --max-time 5 "$$url/health" && echo "  <- NaVILA server OK at $$url" \
		|| { echo "NaVILA server not reachable at $$url (make demo-gpu running? Tailscale up on both?)"; exit 1; }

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

pi-shell: ## On the Pi: shell in the running camera container (ros2 topic hz ...)
	$(STACK_PI) exec pi /entrypoint.sh bash

# --- not implemented yet (build order in README) -----------------------------
bag2ep: ## [step 5] Bag -> canonical episodes (BAG=...)
	@echo "bag2ep: not implemented yet (build step 5)"; exit 1

