from app.league.models import Manager, Player


def test_player_holds_all_fields():
    player = Player(
        id="p1", name="Test Player", position="MID", club="Test FC",
        price=750.0, skill_rating=82.0,
    )
    assert player.id == "p1"
    assert player.position == "MID"
    assert player.price == 750.0


def test_manager_holds_all_fields():
    manager = Manager(id="m1", name="Test Manager", is_bot=True, budget_remaining=9500.0)
    assert manager.id == "m1"
    assert manager.is_bot is True
    assert manager.budget_remaining == 9500.0


def test_player_is_frozen():
    player = Player(id="p1", name="Test", position="GK", club="Test FC", price=500.0, skill_rating=70.0)
    try:
        player.price = 999.0
        raised = False
    except AttributeError:
        raised = True
    assert raised, "Player should be immutable"
