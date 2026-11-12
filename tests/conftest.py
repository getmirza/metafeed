import os
from pathlib import Path

import pytest
from pymongo import MongoClient

from metafeed.db import ensure_indexes

FIXTURES = Path(__file__).parent / "fixtures"
TEST_DB = "metafeed_test"


@pytest.fixture
def fixture_bytes():
    def load(name: str) -> bytes:
        return (FIXTURES / name).read_bytes()

    return load


@pytest.fixture
def db():
    """Real MongoDB (compose service `mongo` in the dev stack). Fails loudly if it is unreachable."""
    uri = os.environ.get("METAFEED_TEST_MONGO_URI", "mongodb://localhost:27017")
    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    client.drop_database(TEST_DB)
    database = client[TEST_DB]
    ensure_indexes(database)
    yield database
    client.drop_database(TEST_DB)
    client.close()
