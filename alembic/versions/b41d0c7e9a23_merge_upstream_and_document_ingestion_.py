# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""merge upstream and document ingestion heads

Revision ID: b41d0c7e9a23
Revises: d81f3c6a2b47, a9d3e7c51f20
Create Date: 2026-12-30 09:09:07.544459

"""

from typing import Sequence, Union


# revision identifiers, used by Alembic.
revision: str = "b41d0c7e9a23"
down_revision: Union[str, Sequence[str], None] = ("d81f3c6a2b47", "a9d3e7c51f20")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
