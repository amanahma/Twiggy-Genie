from app.rules import diet_allows


def test_diet_matrix():
    for diet in ("veg", "eggetarian", "jain", "nonveg"):
        for veg_type in ("veg", "egg", "nonveg"):
            for jain in (False, True):
                if diet == "veg":
                    expected = veg_type == "veg"
                elif diet == "eggetarian":
                    expected = veg_type in {"veg", "egg"}
                elif diet == "jain":
                    expected = jain
                else:
                    expected = True
                assert diet_allows(diet, veg_type, jain) == expected
