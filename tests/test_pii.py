from triage.pii import find_sensitive, redact


def test_redacts_pii_and_secrets_with_typed_placeholders():
    text = ("Nimal (nimal.perera@example.com, +94 77 123 4567) leaked sk_live_4f9a8b7c6d5e4f3a2b1c0d "
            "and AKIAIOSFODNN7EXAMPLE; card 4111 1111 1111 1111 from 10.20.30.40, password: hunter22")
    result = redact(text)
    for raw in ("nimal.perera@example.com", "123 4567", "sk_live_", "AKIAIOSFODNN7EXAMPLE",
                "4111 1111", "10.20.30.40", "hunter22"):
        assert raw not in result.text
    assert result.counts == {"EMAIL": 1, "PHONE": 1, "API_KEY": 1, "AWS_ACCESS_KEY": 1,
                             "CARD_NUMBER": 1, "IP_ADDRESS": 1, "PASSWORD": 1}
    assert "[EMAIL_1]" in result.text


def test_keeps_operational_numbers():
    text = "Gateway returns 429 and 504 since v2.3.1 on 2026-11-28, about 1200 requests"
    assert redact(text).text == text


def test_same_value_gets_same_placeholder():
    result = redact("mail a@example.com then a@example.com again, cc b@example.com")
    assert result.text == "mail [EMAIL_1] then [EMAIL_1] again, cc [EMAIL_2]"


def test_placeholders_are_not_flagged_on_output_scan():
    assert find_sensitive("Contact [EMAIL_1] about key [API_KEY_1] and {NAME}") == {}
    assert find_sensitive("Contact jane@example.com") == {"EMAIL": 1}


def test_ip_at_end_of_sentence_is_redacted():
    assert redact("Sent from 10.20.30.40.").text == "Sent from [IP_ADDRESS_1]."
