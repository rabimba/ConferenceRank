from venue_match import resolve_venue, area_to_categories, norm_acr

CORE = [
    {"id": "52", "acronym": "FSE", "title": "ACM International Conference on the Foundations of Software Engineering", "rank": "A*", "dblp_url": "https://dblp.org/db/conf/sigsoft/fse"},
    {"id": "1475", "acronym": "FSE", "title": "International Workshop on Fast Software Encryption", "rank": "B", "dblp_url": "https://dblp.org/db/conf/fse"},
    {"id": "26", "acronym": "KDD", "title": "ACM International Conference on Knowledge Discovery and Data Mining", "rank": "A*", "dblp_url": "https://dblp.org/db/conf/kdd"},
]


def test_resolve_by_dblp_slug():
    assert resolve_venue("Anything", "X", "https://dblp.org/db/conf/kdd", CORE)["id"] == "26"


def test_resolve_alias_and_overrides():
    assert resolve_venue("ACM Knowledge Discovery and Data Mining", "SIGKDD", None, CORE)["id"] == "26"


def test_resolve_rank_aware_disambiguation():
    # ccfddl "FSE" 2027 entry (conf.researchr.org, title says Foundations of Software Engineering)
    v = resolve_venue("International Conference on the Foundations of Software Engineering", "FSE", None, CORE)
    assert v["id"] == "52"


def test_unresolvable_returns_none():
    assert resolve_venue("Quantum Blockchain Summit", "QBS", None, CORE) is None


def test_area_mapping():
    assert area_to_categories(["AI", "SC", "ZZ"]) == ["Artificial Intelligence", "Cybersecurity & Privacy", "General & Interdisciplinary CS"]
    assert area_to_categories([]) == ["General & Interdisciplinary CS"]


def test_norm_acr():
    assert norm_acr("IEEE VIS") == "ieeevis"


def test_dblp_slug_handles_uni_trier_and_index_html():
    assert resolve_venue("X", "KDD", "https://dblp.uni-trier.de/db/conf/kdd", CORE)["id"] == "26"
    # /index.html suffix must not become the slug
    assert resolve_venue("X", "KDD", "https://dblp.org/db/conf/kdd/index.html", CORE)["id"] == "26"


def test_no_fse_override_without_title_agreement():
    # ccf "FSE" crypto entry (no dblp): must NOT land on A* id 52 via the override
    v = resolve_venue("Fast Software Encryption", "FSE", None, CORE)
    assert v is None or v["id"] != "52"


def test_bare_dblp_slug_in_core_record():
    v = dict(CORE[2], dblp_url="kdd")  # ccfddl-style bare slug
    assert resolve_venue("Anything", "X", "https://dblp.uni-trier.de/db/conf/kdd", [v])["id"] == "26"


def test_tier3_does_not_false_match_on_boilerplate_prefix():
    venues = [
        {"id": "27", "acronym": "MOBICOM", "title": "ACM International Conference on Mobile Computing and Networking", "rank": "A*", "dblp_url": "https://dblp.org/db/conf/mobicom"},
        {"id": "30", "acronym": "ICS", "title": "ACM International Conference on Supercomputing", "rank": "A", "dblp_url": "https://dblp.org/db/conf/ics"},
        {"id": "59", "acronym": "SAC", "title": "ACM Symposium on Applied Computing", "rank": "Multiconference", "dblp_url": "https://dblp.org/db/conf/sac"},
        {"id": "750", "acronym": "SP", "title": "IEEE Symposium on Security and Privacy", "rank": "A*", "dblp_url": "https://dblp.org/db/conf/sp"},
        {"id": "913", "acronym": "AISTATS", "title": "International Conference on Artificial Intelligence and Statistics", "rank": "A", "dblp_url": "https://dblp.org/db/conf/aistats"},
        {"id": "1105", "acronym": "IC", "title": "International Conference on Internet Computing", "rank": "B", "dblp_url": None},
        {"id": "631", "acronym": "CLOUD", "title": "IEEE International Conference on Cloud Computing", "rank": "B", "dblp_url": "https://dblp.org/db/conf/IEEEcloud"},
        {"id": "1313", "acronym": "IJCAI", "title": "International Joint Conference on Artificial Intelligence", "rank": "A*", "dblp_url": "https://dblp.org/db/conf/ijcai"},
        {"id": "909", "acronym": "IC-AI", "title": "International Conference on Artificial Intelligence", "rank": "National: USA", "dblp_url": None},
        {"id": "921", "acronym": "ATC", "title": "International Conference on Advanced and Trusted Computing", "rank": "C", "dblp_url": None},
        {"id": "661", "acronym": "IEEE IS", "title": "IEEE International Conference on Intelligent Systems", "rank": "C", "dblp_url": None},
    ]
    assert resolve_venue("International Conference on Mobility, Sensing and Networking", "MSN", "msn", venues) is None
    assert resolve_venue("ACM International Conference on Computing Frontiers", "CF", "cf", venues) is None
    assert resolve_venue("ACM Symposium on Cloud Computing", "SoCC", "cloud", venues) is None
    assert resolve_venue("CAAI International Conference on Artificial Intelligence", "CICAI", "cicai", venues) is None
    assert resolve_venue("ACM SIGOPS Annual Technical Conference", "ATC", None, venues) is None
    assert resolve_venue("Intelligent Systems Conference", "IntelliSys", "intellisys", venues) is None
    assert resolve_venue("USENIX Symposium on Vehicle Security and Privacy", "VehicleSec", None, venues) is None
    assert resolve_venue("International Conference on Blockchain, Artificial Intelligence, and Trustworthy Systems", "BlockSys", "blocksys", venues) is None
    assert resolve_venue("International Conference on Intelligent Computing", "ICIC", "icic", venues) is None


def test_acronym_and_dblp_collision_rejected_when_titles_disagree():
    venues = [
        {"id": "2348", "acronym": "CHASE", "title": "International Conference on Cooperative and Human Aspects of Software Engineering", "rank": "B", "dblp_url": "https://dblp.org/db/conf/icse-chase"},
        {"id": "1494", "acronym": "WISA", "title": "International Workshop on Information Security Applications", "rank": "National: korea", "dblp_url": "https://dblp.org/db/conf/wisa"},
    ]
    # Different conference sharing acronym CHASE
    assert resolve_venue("IEEE/ACM Conference on Connected Health: Applications, Systems and Engineering Technologies", "CHASE", "chase", venues) is None
    # Upstream wrong DBLP slug wisa for Web Information Systems and Applications
    assert resolve_venue("Web Information Systems and Applications", "WISA", "wisa", venues) is None


def test_sigopsatc_and_esecfse_overrides():
    venues = [
        {"id": "44", "acronym": "ICMR", "title": "International Conference on Multimedia Retrieval", "rank": "B", "dblp_url": None},
        {"id": "1838", "acronym": "USENIX", "title": "Usenix Annual Technical Conference", "rank": "A", "dblp_url": None},
        {"id": "52", "acronym": "FSE", "title": "ACM International Conference on the Foundations of Software Engineering", "rank": "A*", "dblp_url": None},
        {"id": "1209", "acronym": "ICSE", "title": "International Conference on Software Engineering", "rank": "A*", "dblp_url": None},
    ]
    assert resolve_venue("ACM SIGOPS Annual Technical Conference", "SIGOPS ATC", None, venues)["id"] == "1838"
    assert resolve_venue("ACM SIGOPS Annual Technical Conference", "ATC", None, venues)["id"] == "1838"
    assert resolve_venue("ACM International Conference on the Foundations of Software Engineering", "ESEC/FSE", None, venues)["id"] == "52"
