from flask import Flask

from app.rendering.domain import ReviewCardData


def test_review_card_template_escapes_untrusted_content(app: Flask) -> None:
    card = ReviewCardData(
        app_name="Example <App>",
        title="<script>alert(1)</script>",
        body="Helpful & fast",
        rating=5,
        author_name="<Reviewer>",
        app_version_name="2.4.1",
        locale="en-US",
        review_date="September 11, 2026",
        is_test=True,
    )

    with app.app_context():
        rendered = app.jinja_env.get_template("rendering/review_card.html").render(
            card=card,
            inline_styles=True,
            stylesheet="body { color: white; }",
        )

    assert "<script>" not in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    assert "Example &lt;App&gt;" in rendered
    assert "Helpful &amp; fast" in rendered
    assert "TEST PREVIEW" in rendered
