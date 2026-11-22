"""
Unit tests for live commit tool commit_execution_batch in ledger_mcp.
"""

from datetime import datetime, timedelta, timezone
import pytest
from contracts.models.db_models import BatchStatus
from ledger_mcp.server import commit_execution_batch, preview_execution_batch


@pytest.mark.asyncio
async def test_successful_commit_flow(mock_ledger):
    """Test successful live commit flow creates real trades and updates holdings."""
    # 1. Preview a batch
    actions = [
        {"symbol": "TCS", "side": "BUY", "quantity": 10, "price": 3500.0, "stop_loss": 3350.0}
    ]
    preview = await preview_execution_batch(actions=actions, raw_user_text="Buy 10 TCS")
    batch_id = preview["batch_id"]

    # 2. Commit the batch with valid HITL token
    token = "sha256-verified-hitl-supervisor-token"
    commit_res = await commit_execution_batch(batch_id=batch_id, hitl_token=token)

    assert commit_res["status"] == "COMMITTED"
    assert len(commit_res["executed_trades"]) == 1

    # Real trades log updated
    assert len(mock_ledger.real_trades) == 1
    assert mock_ledger.real_trades[0]["symbol"] == "TCS"
    assert mock_ledger.real_trades[0]["quantity"] == 10

    # Holding updated: original 50 + 10 = 60
    assert mock_ledger.real_holdings["TCS"]["quantity"] == 60

    # Batch status marked COMMITTED
    assert mock_ledger.pending_batches[batch_id]["status"] == BatchStatus.COMMITTED


@pytest.mark.asyncio
async def test_idempotent_commit(mock_ledger):
    """Test idempotent commit: calling commit on an already COMMITTED batch is a safe no-op."""
    actions = [
        {"symbol": "INFY", "side": "BUY", "quantity": 10, "price": 1500.0}
    ]
    preview = await preview_execution_batch(actions=actions, raw_user_text="Buy 10 INFY")
    batch_id = preview["batch_id"]
    token = "valid-token"

    res1 = await commit_execution_batch(batch_id=batch_id, hitl_token=token)
    assert res1["status"] == "COMMITTED"

    # Second commit should return ALREADY_COMMITTED and NOT add another trade
    res2 = await commit_execution_batch(batch_id=batch_id, hitl_token=token)
    assert res2["status"] == "ALREADY_COMMITTED"
    assert len(mock_ledger.real_trades) == 1


@pytest.mark.asyncio
async def test_ttl_expiry(mock_ledger):
    """Test TTL expiry: batch created > 15 minutes ago raises ValueError."""
    actions = [
        {"symbol": "INFY", "side": "BUY", "quantity": 5, "price": 1500.0}
    ]
    preview = await preview_execution_batch(actions=actions, raw_user_text="Buy 5 INFY")
    batch_id = preview["batch_id"]

    # Backdate batch created_at to 16 minutes ago
    mock_ledger.pending_batches[batch_id]["created_at"] = datetime.now(timezone.utc) - timedelta(minutes=16)

    with pytest.raises(ValueError, match="expired"):
        await commit_execution_batch(batch_id=batch_id, hitl_token="valid-token")


@pytest.mark.asyncio
async def test_invalid_token_rejection(mock_ledger):
    """Test invalid token rejection: empty or rejected token raises ValueError."""
    actions = [
        {"symbol": "TCS", "side": "BUY", "quantity": 5, "price": 3500.0}
    ]
    preview = await preview_execution_batch(actions=actions, raw_user_text="Buy 5 TCS")
    batch_id = preview["batch_id"]

    # Empty token
    with pytest.raises(ValueError, match="Invalid HITL token"):
        await commit_execution_batch(batch_id=batch_id, hitl_token="")

    # Explicit invalid prefix
    with pytest.raises(ValueError, match="Invalid HITL token"):
        await commit_execution_batch(batch_id=batch_id, hitl_token="INVALID_TOKEN_SIG")
