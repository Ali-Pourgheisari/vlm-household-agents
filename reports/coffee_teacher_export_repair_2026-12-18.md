> **Current result: PASSED.** The accepted follow-up finished on December 18, 2026 at 07:17:50 Europe/Berlin. Both the repaired sequence and a separate plain official replay completed all coffee goals in 39 successful actions. Recording integrity passed for all 39 decisions. Earlier failed attempts are preserved below as history. This is one verified raw demonstration; full-response SFT export and training remain outstanding.

# Coffee demonstration export repair — December 18, 2026

Final status: **failed**. Finished 2026-12-18T07:07:41+01:00.

The teacher adapter inserts an explicit FIND only when the next interaction target is invisible. Every insertion is executed and counted by the official runner. Any rejected action stops repair. A separate plain official replay confirms the recorded sequence with the adapter disabled. The original baseline and model weights are not modified; no model inference or training is run.

Job status: `/data/5pourghe/vlm-household-agents/results/coffee_teacher_repair_20261218T070524+0100/status.json`. Detailed verification: `/data/5pourghe/vlm-household-agents/results/coffee_teacher_repair_20261218T070524+0100/verification/verification.json`.

```json
{
  "state": "failed",
  "started_berlin": "2026-12-18T07:05:24+01:00",
  "command": [
    "/usr/bin/python3",
    "/data/5pourghe/vlm-household-agents/scripts/verify_coffee_teacher.py",
    "--output-dir",
    "/data/5pourghe/vlm-household-agents/results/coffee_teacher_repair_20261218T070524+0100/verification",
    "--repair-navigation",
    "--reuse-generation",
    "/data/5pourghe/vlm-household-agents/results/coffee_teacher_20261217T164552+0100"
  ],
  "bundle": "/data/5pourghe/vlm-household-agents/results/coffee_teacher_repair_20261218T070524+0100/verification",
  "exit_code": 1,
  "summary": {
    "generate": {
      "status": "complete",
      "steps": 39,
      "full_task_pass": true,
      "verified_coffee_events": [
        1
      ],
      "all_replay_actions_successful": false,
      "replay_failed_actions": [],
      "model_action_labels_valid": false,
      "invalid_labels": [],
      "missing_images": [],
      "goal": {
        "location_goals": [],
        "state_goals": [
          {
            "object_type": "CoffeeMachine",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Toaster",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "StoveKnob",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Microwave",
            "state": "isOpen",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Fridge",
            "state": "isOpen",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Faucet",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Mug",
            "state": "isDirty",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Mug",
            "state": "isFilledWithLiquid",
            "value": false,
            "outcome": "success"
          }
        ],
        "put_away_goals": [
          {
            "object_type": "Mug",
            "outcome": "success"
          }
        ],
        "action_goals": {
          "Drink Coffee": true
        },
        "contents_goals": []
      }
    },
    "repair": {
      "status": "error",
      "steps": 21,
      "full_task_pass": false,
      "verified_coffee_events": [],
      "all_replay_actions_successful": false,
      "replay_failed_actions": [
        {
          "index": 21,
          "action": "empty",
          "object": "Mug"
        }
      ],
      "model_action_labels_valid": true,
      "invalid_labels": [],
      "missing_images": [],
      "goal": {}
    },
    "replay": {
      "status": "not_run"
    },
    "ready_for_recording": false,
    "within_original_soft_limit": false
  },
  "finished_berlin": "2026-12-18T07:07:41+01:00"
}
```

A passing raw demonstration still needs an agreed full-response/memory convention and scene splits before a larger SFT corpus or training run. One setup does not establish reliability across scenes.


## Follow-up verification running

The exporter now also omits a redundant EMPTY only when live state confirms no liquid remains. Five focused tests pass. A fresh detached run is testing the corrected queue and a separate plain replay: `/data/5pourghe/vlm-household-agents/results/coffee_teacher_repair_20261218T070949+0100/status.json`. Its supervisor will append the final outcome here and update progress.md automatically.


# Coffee demonstration export repair — December 18, 2026

Final status: **passed**. Finished 2026-12-18T07:17:50+01:00.

The teacher adapter inserts an explicit FIND only when the next interaction target is invisible. Every insertion is executed and counted by the official runner. Redundant EMPTY instructions are omitted only when liquid is already absent, with provenance. Any rejected action stops repair. A separate plain official replay confirms the recorded sequence with the adapter disabled. The original baseline and model weights are not modified; no model inference or training is run.

Job status: `/data/5pourghe/vlm-household-agents/results/coffee_teacher_repair_20261218T070949+0100/status.json`. Detailed verification: `/data/5pourghe/vlm-household-agents/results/coffee_teacher_repair_20261218T070949+0100/verification/verification.json`.

```json
{
  "state": "passed",
  "started_berlin": "2026-12-18T07:09:49+01:00",
  "command": [
    "/usr/bin/python3",
    "/data/5pourghe/vlm-household-agents/scripts/verify_coffee_teacher.py",
    "--output-dir",
    "/data/5pourghe/vlm-household-agents/results/coffee_teacher_repair_20261218T070949+0100/verification",
    "--repair-navigation",
    "--reuse-generation",
    "/data/5pourghe/vlm-household-agents/results/coffee_teacher_20261217T164552+0100"
  ],
  "bundle": "/data/5pourghe/vlm-household-agents/results/coffee_teacher_repair_20261218T070949+0100/verification",
  "exit_code": 0,
  "summary": {
    "generate": {
      "status": "complete",
      "steps": 39,
      "full_task_pass": true,
      "verified_coffee_events": [
        1
      ],
      "all_replay_actions_successful": false,
      "replay_failed_actions": [],
      "model_action_labels_valid": false,
      "invalid_labels": [],
      "missing_images": [],
      "goal": {
        "location_goals": [],
        "state_goals": [
          {
            "object_type": "CoffeeMachine",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Toaster",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "StoveKnob",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Microwave",
            "state": "isOpen",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Fridge",
            "state": "isOpen",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Faucet",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Mug",
            "state": "isDirty",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Mug",
            "state": "isFilledWithLiquid",
            "value": false,
            "outcome": "success"
          }
        ],
        "put_away_goals": [
          {
            "object_type": "Mug",
            "outcome": "success"
          }
        ],
        "action_goals": {
          "Drink Coffee": true
        },
        "contents_goals": []
      }
    },
    "repair": {
      "status": "complete",
      "steps": 39,
      "full_task_pass": true,
      "verified_coffee_events": [
        1
      ],
      "all_replay_actions_successful": true,
      "replay_failed_actions": [],
      "model_action_labels_valid": true,
      "invalid_labels": [],
      "missing_images": [],
      "goal": {
        "location_goals": [],
        "state_goals": [
          {
            "object_type": "CoffeeMachine",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Toaster",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "StoveKnob",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Microwave",
            "state": "isOpen",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Fridge",
            "state": "isOpen",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Faucet",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Mug",
            "state": "isDirty",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Mug",
            "state": "isFilledWithLiquid",
            "value": false,
            "outcome": "success"
          }
        ],
        "put_away_goals": [
          {
            "object_type": "Mug",
            "outcome": "success"
          }
        ],
        "action_goals": {
          "Drink Coffee": true
        },
        "contents_goals": []
      }
    },
    "replay": {
      "status": "complete",
      "steps": 39,
      "full_task_pass": true,
      "verified_coffee_events": [
        1
      ],
      "all_replay_actions_successful": true,
      "replay_failed_actions": [],
      "model_action_labels_valid": true,
      "invalid_labels": [],
      "missing_images": [],
      "goal": {
        "location_goals": [],
        "state_goals": [
          {
            "object_type": "CoffeeMachine",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Toaster",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "StoveKnob",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Microwave",
            "state": "isOpen",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Fridge",
            "state": "isOpen",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Faucet",
            "state": "isToggled",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Mug",
            "state": "isDirty",
            "value": false,
            "outcome": "success"
          },
          {
            "object_type": "Mug",
            "state": "isFilledWithLiquid",
            "value": false,
            "outcome": "success"
          }
        ],
        "put_away_goals": [
          {
            "object_type": "Mug",
            "outcome": "success"
          }
        ],
        "action_goals": {
          "Drink Coffee": true
        },
        "contents_goals": []
      }
    },
    "ready_for_recording": true,
    "within_original_soft_limit": true
  },
  "recording_validation": {
    "passed": true,
    "decisions": 39,
    "current_image_pairs": 39,
    "previous_image_pairs": 38,
    "scope": "Verified raw demonstration index; full-response SFT export and training are not performed."
  },
  "finished_berlin": "2026-12-18T07:17:50+01:00"
}
```

A passing raw demonstration still needs an agreed full-response/memory convention and scene splits before a larger SFT corpus or training run. One setup does not establish reliability across scenes.
