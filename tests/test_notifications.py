"""
tests/test_notifications.py — Mixtape

Tests for notification-triggering logic.
"""

import pytest
from app import create_app, db
from models import User, Song
from services.notification_service import rate_song, get_notifications


@pytest.fixture
def app():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})
    with app.app_context():
        db.create_all()
        yield app
        db.drop_all()


@pytest.fixture
def sharer_and_song(app):
    """Create a song sharer and a song they shared."""
    with app.app_context():
        sharer = User(username="sharer", email="sharer@example.com")
        db.session.add(sharer)
        db.session.flush()

        song = Song(title="Night Drive", artist="The Wanderers", shared_by=sharer.id)
        db.session.add(song)
        db.session.commit()

        yield {"sharer": sharer, "song": song}


@pytest.fixture
def rater(app):
    """Create a second user, distinct from the sharer, to rate songs."""
    with app.app_context():
        u = User(username="rater", email="rater@example.com")
        db.session.add(u)
        db.session.commit()
        yield u


def test_rating_notifies_the_song_sharer(app, sharer_and_song, rater):
    """Rating a friend's song should notify the person who shared it."""
    with app.app_context():
        sharer_id = sharer_and_song["sharer"].id
        song_id = sharer_and_song["song"].id

        rate_song(rater.id, song_id, 5)

        notifs = get_notifications(sharer_id)
        assert len(notifs) == 1  # Bug causes this to be 0


def test_rating_notification_has_correct_type_and_content(app, sharer_and_song, rater):
    """The notification created by a rating should be typed and worded correctly."""
    with app.app_context():
        sharer_id = sharer_and_song["sharer"].id
        song_id = sharer_and_song["song"].id

        rate_song(rater.id, song_id, 4)

        notifs = get_notifications(sharer_id)
        assert notifs[0]["type"] == "song_rated"
        assert "rater" in notifs[0]["body"]
        assert "Night Drive" in notifs[0]["body"]
        assert "4" in notifs[0]["body"]


def test_rating_your_own_song_does_not_notify_yourself(app, sharer_and_song):
    """A user rating a song they shared themselves should not get a notification."""
    with app.app_context():
        sharer = sharer_and_song["sharer"]
        song_id = sharer_and_song["song"].id

        rate_song(sharer.id, song_id, 3)

        notifs = get_notifications(sharer.id)
        assert notifs == []


def test_updating_an_existing_rating_still_notifies(app, sharer_and_song, rater):
    """Re-rating a song (updating the existing rating) should still notify the sharer."""
    with app.app_context():
        sharer_id = sharer_and_song["sharer"].id
        song_id = sharer_and_song["song"].id

        rate_song(rater.id, song_id, 2)
        rate_song(rater.id, song_id, 5)  # same user re-rates

        notifs = get_notifications(sharer_id)
        assert len(notifs) == 2  # one notification per rate_song call