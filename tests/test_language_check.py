from config.engine_config import AIConfig
from models.enums import AIBand, Flag
from services.ai_detection.detector import assess_ai
from services.normalization.language_check import looks_non_english
from tests.doc_factory import make_doc, original_text

ENGLISH = (
    "The company delivers groceries in under fifteen minutes from small urban warehouses. "
    "Delivery costs are still high, and investors want a clear plan for reaching profit within "
    "two years. The founders think that the answer is a larger basket per order, which would "
    "spread the rider cost over more items, but they have not tested it in all of their cities."
)
SPANISH = (
    "La empresa reparte alimentos en menos de quince minutos desde pequeños almacenes urbanos. "
    "Los costes de reparto siguen siendo altos y los inversores piden un plan claro para alcanzar "
    "la rentabilidad en los próximos dos años, sin perder clientes ni reducir la calidad del "
    "servicio que ofrece hoy en tres ciudades del país."
)
HINDI = (
    "कंपनी शहर के छोटे गोदामों से पंद्रह मिनट में किराने का सामान पहुंचाती है। "
    "डिलीवरी की लागत अभी भी अधिक है और निवेशक अगले दो वर्षों में लाभ कमाने की स्पष्ट योजना चाहते हैं। "
) * 3
BULLETS = (
    "Key risks: rider churn, high discounts, low basket size, weak supplier terms, cold chain "
    "losses, rent of dark stores in prime areas, rising fuel cost, competition from rivals with "
    "deeper funding, slow repeat orders, poor app ratings in two cities, limited private label "
    "range, festival demand spikes, staff training gaps."
)


def test_english_prose_and_bullets_pass():
    assert not looks_non_english(ENGLISH)
    assert not looks_non_english(BULLETS)
    assert not looks_non_english(original_text(3))


def test_other_languages_are_flagged():
    assert looks_non_english(SPANISH)
    assert looks_non_english(HINDI)


def test_short_text_is_never_judged():
    assert not looks_non_english("Hola, gracias por todo.")


def test_ai_step_abstains_on_non_english_docs():
    doc = make_doc("es.docx", SPANISH)
    doc.flags.add(Flag.NON_ENGLISH)
    result = assess_ai(doc, AIConfig())
    assert result.band is AIBand.DISABLED
    assert "English-only" in result.note


def test_pipeline_flags_non_english_text_but_not_english():
    from services.pipeline import _post_extraction_flags

    es, en = make_doc("es.docx", SPANISH), make_doc("en.docx", ENGLISH)
    _post_extraction_flags([es, en])
    assert Flag.NON_ENGLISH in es.flags
    assert Flag.NON_ENGLISH not in en.flags
