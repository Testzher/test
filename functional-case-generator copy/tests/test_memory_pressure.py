from src.utils.memory_pressure import apply_memory_efficient_runtime, release_gc


class _FakeGenerator:
    max_prompt_length = 100000
    max_tokens = 32768


class _FakeAgent:
    kb_cache_enabled = True
    kb_cache_max_size = 256
    generator = _FakeGenerator()


def test_apply_memory_efficient_runtime_caps_generator():
    agent = _FakeAgent()
    flags = apply_memory_efficient_runtime(
        {"memory_efficient_mode": True, "memory_max_prompt_length": 50000, "memory_max_tokens": 8192},
        {"max_prompt_length": 100000, "max_tokens": 32768},
        agent=agent,
    )
    assert flags["enabled"] is True
    assert agent.generator.max_prompt_length == 50000
    assert agent.generator.max_tokens == 8192
    assert agent.kb_cache_max_size == 32


def test_release_gc_returns_int():
    assert isinstance(release_gc(), int)
