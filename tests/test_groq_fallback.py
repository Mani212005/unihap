"""
==============================================================================
FILE: tests/test_groq_fallback.py
PURPOSE:
    Tests Groq LLM multi-model fallback router under simulated model retirement
    and endpoint errors.
==============================================================================
"""

from unittest.mock import MagicMock

from unihap.config import settings
from unihap.layers.l2_classify.classifier import ProductClassifier
from unihap.layers.l6_extraction.extractor import AttributeExtractor


def test_groq_config_models():
    assert "llama-3.1-70b-versatile" in settings.groq_fallback_models
    assert "qwen-2.5-32b" in settings.groq_fallback_models
    assert "llama-3.1-8b-instant" in settings.groq_fallback_models


def test_groq_extractor_fallback_behavior():
    extractor = AttributeExtractor()
    mock_client = MagicMock()

    # Simulate primary model failing with 404, fallback model succeeding
    mock_success_call = MagicMock()
    mock_success_call.choices = [
        MagicMock(
            message=MagicMock(
                content='{"extracted_attributes": [{"attribute_name": "Series", "value": "Professional Series", "evidence_span": "Series: Professional Series"}]}'
            )
        )
    ]

    mock_client.chat.completions.create.side_effect = [
        Exception("Model decommissioned"),
        mock_success_call,
    ]
    extractor.groq_client = mock_client

    lov_dict = {"Series": ["Professional Series", "Standard Series"]}
    res = extractor._extract_via_groq("Some markdown text with Series: Professional Series", ["Series"], lov_dict)

    assert "Series" in res
    assert res["Series"]["value"] == "Professional Series"
    # Proves fallback was invoked after primary model exception
    assert mock_client.chat.completions.create.call_count == 2


def test_groq_classifier_fallback_behavior():
    classifier = ProductClassifier()
    mock_client = MagicMock()

    mock_success_call = MagicMock()
    mock_success_call.choices = [
        MagicMock(
            message=MagicMock(
                content='{"selected_classpath": "Tools > Power Tool Accessories > Saw Blades", "confidence": 0.95}'
            )
        )
    ]

    mock_client.chat.completions.create.side_effect = [
        Exception("Model decommissioned"),
        mock_success_call,
    ]
    classifier.groq_client = mock_client

    cp = classifier._groq_tie_break("12 inch carbide tipped miter saw blade")

    assert cp is not None
    assert cp.department == "Tools"
    assert cp.category_class == "Power Tool Accessories"
    assert cp.fine_category == "Saw Blades"
    assert mock_client.chat.completions.create.call_count == 2
