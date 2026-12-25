import random

import pytest


@pytest.mark.seed_scope
def test_replay(scope_seed):
    assert random.random() == random.Random(scope_seed).random()
