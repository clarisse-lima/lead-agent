import prompts


def test_the_prompt_holds_the_clinic_date_and_knowledge(set_clock):
    set_clock("2030-01-07T23:30")
    prompt = prompts.build_system_prompt()
    assert "Today is Monday, 2030-01-07." in prompt
    assert prompts.KNOWLEDGE_FILE.read_text(encoding="utf-8") in prompt
