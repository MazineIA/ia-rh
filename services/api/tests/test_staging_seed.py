import pytest

from app.config import Settings
from app.staging_seed import seed_synthetic_staging


@pytest.mark.anyio
async def test_staging_seed_is_forbidden_outside_test() -> None:
    with pytest.raises(RuntimeError, match="restricted"):
        await seed_synthetic_staging(Settings(environment="production"))
