from agent import AGENT_NAME, INSTRUCTIONS, server


def test_cloud_entrypoint_has_expected_dispatch_name_and_safety_rules() -> None:
    assert AGENT_NAME == "ia-rh-interviewer"
    assert server is not None
    assert "não confiável" in INSTRUCTIONS
    assert "Não avalie" in INSTRUCTIONS
    assert "característica protegida" in INSTRUCTIONS
