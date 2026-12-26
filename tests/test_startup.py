import config
from app import app


def test_pages_and_assets_load():
    client = app.test_client()
    for path in ["/", "/dashboard", "/static/css/style.css",
                 "/static/js/main.js", "/static/img/workspace.jpg"]:
        assert client.get(path).status_code == 200


def test_brand_and_footer_shown():
    page = app.test_client().get("/").get_data(as_text=True)
    assert config.PRODUCT_NAME in page and config.FOOTER in page
