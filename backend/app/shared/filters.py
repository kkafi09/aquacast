from sqlalchemy import Table

from app.shared.params import EffortFilters, YearRange


def year_conditions(table: Table, f: YearRange) -> list:
    conds = []
    if f.year_from is not None:
        conds.append(table.c.year >= f.year_from)
    if f.year_to is not None:
        conds.append(table.c.year <= f.year_to)
    return conds


def effort_conditions(table: Table, f: EffortFilters) -> list:
    conds = year_conditions(table, f)
    if f.flag is not None:
        conds.append(table.c.flag == f.flag)
    if f.geartype is not None:
        conds.append(table.c.geartype == f.geartype)
    return conds
