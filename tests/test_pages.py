"""Every designed page renders as HTML for the roles that may see it,
and stays closed for the roles that may not."""
import pytest

PAGES = {
    "stu.an":        {"/": 200, "/me": 200, "/courses": 200, "/courses/IS101": 200,
                      "/students/523H0101": 200, "/students/523H0101/grades": 200,
                      "/students": 200, "/audit": 403, "/policy": 403, "/users": 403},
    "lec.tuan":      {"/": 200, "/courses": 200, "/courses/IS101": 200, "/students": 200,
                      "/students/523H0101": 200, "/students/523H0101/grades": 200,
                      "/me": 404, "/audit": 403, "/users": 403},
    "registrar.hoa": {"/": 200, "/students": 200, "/students/523H0101": 200, "/courses": 200,
                      "/courses/IS101": 200, "/audit": 403, "/policy": 403, "/users": 403},
    "auditor.minh":  {"/": 200, "/audit": 200, "/policy": 200, "/users": 200,
                      "/students": 403, "/courses": 403},
    "admin.linh":    {"/": 200, "/users": 200, "/policy": 200,
                      "/students": 403, "/courses": 403, "/audit": 403},
    "ta.khoa":       {"/": 200, "/me": 200, "/courses/IS101": 200},
    "dr.lan":        {"/": 200, "/courses/WEB202": 200, "/students": 200},
}


@pytest.mark.parametrize("username", PAGES)
def test_pages_render_for_each_role(as_user, username):
    user = as_user(username)
    for path, expected in PAGES[username].items():
        response = user.get_html(path)
        assert response.status_code == expected, f"{username} {path}"
        body = response.get_data(as_text=True)
        assert "<!doctype html>" in body.lower()
        assert "Traceback" not in body


def test_policy_page_embeds_data_without_breaking_out(as_user):
    html = as_user("auditor.minh").get_html("/policy").get_data(as_text=True)
    assert 'id="policy-data"' in html
    start = html.index('id="policy-data">') + len('id="policy-data">')
    block = html[start:html.index("</script>", start)]
    assert "<" not in block                                # tojson escapes <, > and &
