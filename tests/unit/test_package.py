import lexlegis


def test_package_exports_the_public_names() -> None:
    assert sorted(lexlegis.__all__) == [
        "Action",
        "C",
        "Gen",
        "Law",
        "Report",
        "Step",
        "action",
        "execute",
    ]
