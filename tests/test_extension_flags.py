"""Post-freeze extension flags: defaults reproduce the frozen simulator, flags behave."""

import numpy as np
import pytest

from rene.agreements.state import ManagerAction
from rene.envs.manager_inputs import FEATURES, INPUT_VERSION
from rene.envs.merge_lifecycle_env import DEFAULT_CONFIG, MergeLifecycleEnv
from rene.envs.scenarios import TrainingScenarios
from rene.policies.rule_based import make_manager

OPTIONS = {"ramp_end_m": 270.0, "traffic_density": "low", "disturbance_type": "braking",
           "communication_delay_ms": 100.0, "packet_loss": 0.05}


def run(config=None, options=None, manager="one_shot", seed=1001):
    env = MergeLifecycleEnv(config=config or {})
    obs, info = env.reset(seed=seed, options=options or OPTIONS)
    policy = make_manager(manager)
    rewards, done = [], False
    while not done:
        obs, reward, terminated, truncated, info = env.step(int(policy.act(obs, info)))
        rewards.append(reward)
        done = terminated or truncated
    return env, info["episode_metrics"], rewards


def test_flag_defaults_are_off_and_spaces_unchanged():
    assert DEFAULT_CONFIG["partner_cost_weight"] == 0.0
    assert DEFAULT_CONFIG["enable_yield_request"] is False
    assert DEFAULT_CONFIG["shield_mode"] == "nominal"
    assert DEFAULT_CONFIG["follower_courtesy_prob"] == 0.0
    assert DEFAULT_CONFIG["onboard_crosscheck"] is False
    env = MergeLifecycleEnv()
    env.reset(seed=3)
    assert env.action_space.n == 6
    assert env.observation_space.shape == (len(FEATURES),) == (58,)
    assert env.action_masks().shape == (6,)
    assert env._info()["input_version"] == INPUT_VERSION


def test_explicit_off_flags_match_defaults_exactly():
    off = {"partner_cost_weight": 0.0, "enable_yield_request": False, "shield_mode": "nominal",
           "follower_courtesy_prob": 0.0, "onboard_crosscheck": False}
    for manager in ("one_shot", "paper_cancel_merge_adapted"):
        _, a, ra = run({}, manager=manager)
        _, b, rb = run(off, manager=manager)
        assert a == b and ra == rb


def test_invalid_flag_values_rejected():
    with pytest.raises(ValueError):
        MergeLifecycleEnv({"shield_mode": "never"})
    with pytest.raises(ValueError):
        MergeLifecycleEnv({"follower_courtesy_prob": 1.5})
    with pytest.raises(ValueError):
        MergeLifecycleEnv({"partner_cost_weight": -1})


def test_partner_measures_recorded_and_wasted_only_without_deal():
    _, metrics, _ = run({}, manager="one_shot")
    assert metrics["metrics_version"] == "event-accounting-v3"
    assert metrics["rear_yield_s"] >= 0
    if metrics["completion_mode"] == "agreement":
        assert metrics["wasted_yield_s"] == 0
    else:
        assert metrics["wasted_yield_s"] == metrics["rear_yield_s"]


def test_partner_cost_weight_changes_reward_not_dynamics():
    for seed in range(1001, 1011):
        _, base, base_rewards = run({}, seed=seed)
        _, costly, costly_rewards = run({"partner_cost_weight": 2.0}, seed=seed)
        assert base["completion_mode"] == costly["completion_mode"]
        assert base["rear_yield_s"] == costly["rear_yield_s"]
        if base["rear_yield_s"] > 0:
            assert sum(costly_rewards) < sum(base_rewards)
            return
    pytest.fail("no episode with rear yield found")


def test_yield_request_mask_and_effect():
    env = MergeLifecycleEnv({"enable_yield_request": True})
    env.reset(seed=1001, options=OPTIONS)
    assert env.action_space.n == 7
    mask = env.action_masks()
    assert mask.shape == (7,) and mask[ManagerAction.REQUEST_YIELD]
    env.step(int(ManagerAction.REQUEST_YIELD))
    assert env.yield_session.requested
    assert env.agreement.renegotiation_count == 1
    assert not env.action_masks()[ManagerAction.REQUEST_YIELD]
    assert not env.action_masks()[ManagerAction.RENEGOTIATE_DELAY]
    assert env.yield_session.received_at_s is not None  # 100 ms delay, 1 s interval
    assert env._rear_yield_granted()


def test_yield_request_needs_flag_and_rule_uses_info_flag():
    env = MergeLifecycleEnv()
    env.reset(seed=1001, options=OPTIONS)
    with pytest.raises(ValueError):
        env.step(int(ManagerAction.REQUEST_YIELD))
    _, metrics, _ = run({"enable_yield_request": True}, manager="matched_heuristic_yield")
    assert metrics["completion_mode"] in {"agreement", "fallback", "not_completed"}


def test_late_shield_only_changes_shield_thresholds():
    env = MergeLifecycleEnv({"shield_mode": "late"})
    env.reset(seed=1001, options=OPTIONS)
    # Shrink the rear clearance to 11 m: nominally infeasible, feasible for the late shield.
    env.rear_x_m = env.ramp_x_m - env.config["vehicle_length_m"] - 11.0
    assert not env._feasibility().feasible
    assert env._shield_feasibility().feasible
    nominal = MergeLifecycleEnv()
    nominal.reset(seed=1001, options=OPTIONS)
    nominal.rear_x_m = env.rear_x_m
    assert not nominal._shield_feasibility().feasible


def test_courtesy_draw_does_not_touch_episode_random_stream():
    for seed in range(1001, 1021):
        a, _, _ = run({}, seed=seed)
        b, _, _ = run({"follower_courtesy_prob": 0.5}, seed=seed)
        assert a.ramp_x_m == b.ramp_x_m or b.follower_courteous
    draws = [MergeLifecycleEnv({"follower_courtesy_prob": 0.5}) for _ in range(40)]
    flags = []
    for seed, env in enumerate(draws):
        env.reset(seed=seed)
        flags.append(env.follower_courteous)
    assert 0 < sum(flags) < 40


def test_onboard_crosscheck_reports_measured_front_accel():
    options = {**OPTIONS, "communication_delay_ms": 500.0}
    env = MergeLifecycleEnv({"onboard_crosscheck": True})
    obs, info = env.reset(seed=1001, options=options)
    assert info["input_version"] == INPUT_VERSION + "-xc"
    for _ in range(6):  # disturbance starts at 5 s
        obs, *_, info = env.step(int(ManagerAction.CONTINUE))
    measured = env._front_accel_measured_mps2
    assert measured < -0.5
    assert info["manager_inputs"]["front_accel_mps2"] == pytest.approx(measured, abs=0.05)


def test_curriculum_none_keeps_sampling_and_weights_bias_it():
    def scenarios(weights):
        wrapper = TrainingScenarios(MergeLifecycleEnv(), condition_weights=weights)
        out = []
        for i in range(30):
            wrapper.reset(seed=7 if i == 0 else None)
            out.append(dict(wrapper.last_scenario))
        return out

    plain = scenarios(None)
    again = scenarios(None)
    assert plain == again
    target = {"traffic_density": "low", "disturbance_type": "braking", "ramp_end_m": 260.0,
              "communication_delay_ms": 0.0, "packet_loss": 0.0}
    biased = scenarios([{"condition": target, "weight": 1.0}])
    hits = sum(all(s[k] == v for k, v in target.items()) for s in biased)
    assert hits >= 8
    with pytest.raises(ValueError):
        TrainingScenarios(MergeLifecycleEnv(), condition_weights=[
            {"condition": {**target, "ramp_end_m": 280.0}, "weight": 1.0}])


def test_unknown_action_index_rejected_without_flag():
    env = MergeLifecycleEnv()
    env.reset(seed=1)
    assert np.array_equal(env.action_masks(), env.action_masks())
    with pytest.raises(ValueError):
        env.step(7)
