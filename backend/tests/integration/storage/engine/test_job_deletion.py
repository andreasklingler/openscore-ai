from app.storage.engine.job_deletion import (
    JOB_DATA_ROW_TYPES,
)
from app.storage.engine.tables import (
    JobRow,
    TableBase,
)


def test_job_deletion_covers_every_table_that_refers_to_a_job() -> None:
    referring_tables = {
        table.name
        for table in TableBase.metadata.tables.values()
        if any(key.column.table.name == JobRow.__tablename__ for key in table.foreign_keys)
    }

    covered_tables = {row_type.__tablename__ for row_type in JOB_DATA_ROW_TYPES}

    assert covered_tables == referring_tables
