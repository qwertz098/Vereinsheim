from datetime import date

from app.fees import Category, MemberFacts, Period, Rate, charges, earliest_leaving, months_in, period_of

H1 = Period(date(2026, 1, 1), date(2026, 6, 30))
BASE = Rate("person", None, None, 6000, date(2020, 1, 1))  # 60 € per half year
KIDS = Category(1, "Kinder", 0, 17)
PENSION = Category(2, "Rentner")  # by hand only


def member(i, **kw):
    return MemberFacts(id=i, name=f"M{i}", joined_on=kw.pop("joined_on", date(2020, 1, 1)),
                       left_on=kw.pop("left_on", None), **kw)


def test_periods():
    assert period_of(date(2026, 3, 15), 6) == H1
    assert period_of(date(2026, 7, 1), 6) == Period(date(2026, 7, 1), date(2026, 12, 31))
    assert period_of(date(2026, 2, 1), 12, year_start_month=8) == Period(date(2025, 8, 1), date(2026, 7, 31))
    assert period_of(date(2026, 2, 28), 1) == Period(date(2026, 2, 1), date(2026, 2, 28))
    assert months_in(H1, date(2026, 3, 31), None) == 4
    assert months_in(H1, None, date(2025, 12, 31)) == 0


def test_notice_six_weeks_before_half_year_end():
    assert earliest_leaving(date(2026, 5, 19), 6, 6) == date(2026, 6, 30)  # 6 weeks before 30 June
    assert earliest_leaving(date(2026, 5, 20), 6, 6) == date(2026, 12, 31)  # one day late: next half year


def test_full_and_prorated():
    ms = [member(1), member(2, joined_on=date(2026, 4, 30)), member(3, left_on=date(2026, 1, 1))]
    by_month = {c.member_ids[0]: c.amount_cents for c in charges(ms, [BASE], [], {}, H1, "month")}
    assert by_month == {1: 6000, 2: 3000, 3: 1000}  # April started: 3 months; January started: 1 month
    by_period = {c.member_ids[0]: c.amount_cents for c in charges(ms, [BASE], [], {}, H1, "period")}
    assert by_period == {1: 6000, 2: 6000, 3: 6000}


def test_left_before_period_pays_nothing():
    assert charges([member(1, left_on=date(2025, 12, 31))], [BASE], [], {}, H1, "month") == []


def test_categories_by_age_and_by_hand():
    rates = [BASE, Rate("person", None, 1, 3000, date(2020, 1, 1)), Rate("person", None, 2, 4000, date(2020, 1, 1))]
    ms = [member(1, birth_date=date(2010, 5, 1)), member(2, birth_date=date(1950, 1, 1), category_id=2),
          member(3, birth_date=date(2008, 1, 1))]  # 18 on 1 Jan: adult
    got = {c.member_ids[0]: c.amount_cents for c in charges(ms, rates, [KIDS, PENSION], {}, H1, "month")}
    assert got == {1: 3000, 2: 4000, 3: 6000}


def test_department_dates_and_newer_rates():
    rates = [BASE, Rate("person", 7, None, 2400, date(2020, 1, 1)), Rate("person", 7, None, 3600, date(2026, 1, 1))]
    ms = [member(1, departments=((7, date(2026, 3, 1), date(2026, 4, 15)),))]
    got = sorted((c.department_id or 0, c.amount_cents) for c in charges(ms, rates, [], {}, H1, "month"))
    assert got == [(0, 6000), (7, 1200)]  # March and April of 36 €: 2/6


def test_family_rate_replaces_individual_fees():
    rates = [BASE, Rate("family", None, None, 9000, date(2020, 1, 1)), Rate("person", 7, None, 2400, date(2020, 1, 1))]
    ms = [member(1, family_id=5), member(2, family_id=5, departments=((7, date(2020, 1, 1), None),)), member(3)]
    got = charges(ms, rates, [], {5: 1}, H1, "month")
    family = [c for c in got if c.kind == "family"]
    assert len(family) == 1 and family[0].amount_cents == 9000 and family[0].payer_id == 1
    assert set(family[0].member_ids) == {1, 2}
    # the department fee of member 2 has no family rate: still charged, to the family's payer
    dep = [c for c in got if c.department_id == 7]
    assert dep[0].payer_id == 1 and dep[0].amount_cents == 2400
    assert [c.payer_id for c in got if c.member_ids == (3,)] == [3]


def test_family_without_payer_is_marked():
    rates = [BASE, Rate("family", None, None, 9000, date(2020, 1, 1))]
    got = charges([member(1, family_id=5), member(2, family_id=5)], rates, [], {5: None}, H1, "month")
    assert got[0].payer_id is None


def test_exempt_and_no_rate():
    assert charges([member(1, exempt=True)], [BASE], [], {}, H1, "month") == []
    assert charges([member(1)], [], [], {}, H1, "month") == []


def test_leaving_and_rejoining_a_department_pays_each_month_once():
    rates = [BASE, Rate("person", 7, None, 3600, date(2020, 1, 1))]
    stints = ((7, date(2026, 1, 1), date(2026, 3, 10)), (7, date(2026, 3, 20), None))
    got = [c for c in charges([member(1, departments=stints)], rates, [], {}, H1, "month") if c.department_id == 7]
    assert len(got) == 1 and got[0].months == 6 and got[0].amount_cents == 3600


def test_family_months_are_the_union_of_its_members():
    rates = [Rate("family", None, None, 6000, date(2020, 1, 1))]
    ms = [member(1, family_id=5, left_on=date(2026, 2, 28)), member(2, family_id=5, joined_on=date(2026, 5, 1))]
    got = charges(ms, rates, [], {5: 1}, H1, "month")
    assert got[0].months == 4 and got[0].amount_cents == 4000  # Jan, Feb, May, June


def test_family_rate_zero_is_free():
    rates = [BASE, Rate("family", None, None, 0, date(2020, 1, 1))]
    assert charges([member(1, family_id=5), member(2, family_id=5)], rates, [], {5: 1}, H1, "month") == []


def test_families_keep_their_id():
    rates = [Rate("family", None, None, 9000, date(2020, 1, 1))]
    got = charges([member(1, family_id=5), member(2, family_id=6)], rates, [], {5: None, 6: None}, H1, "month")
    assert sorted(c.family_id for c in got) == [5, 6]


# --- family cap (decisions 2026-12-21: "Familienbeitrag zur deckelung vorschlagen") ----------------------------------

FAMILY = Rate("family", None, None, 12000, date(2020, 1, 1))  # 120 € per half year for the whole family
SWIM = 7  # a department
SWIM_PERSON = Rate("person", SWIM, None, 3000, date(2020, 1, 1))
SWIM_FAMILY = Rate("family", SWIM, None, 5000, date(2020, 1, 1))
KIDS_BASE = Rate("person", None, 1, 3500, date(2020, 1, 1))  # children pay 35 €


def _family(got, scope=None):
    return next(c for c in got if c.kind == "family" and c.department_id == scope)


def test_family_cap_off_keeps_the_family_fee_and_tells_the_difference():
    ms = [member(1, family_id=5), member(2, family_id=5, birth_date=date(2015, 3, 1))]  # 60 + 35 = 95
    got = charges(ms, [BASE, KIDS_BASE, FAMILY], [KIDS], {5: 1}, H1, "month")
    c = _family(got)
    assert (c.amount_cents, c.family_cents, c.individual_cents, c.capped, c.over_individual) == \
        (12000, 12000, 9500, False, True)


def test_family_cap_on_pays_the_individual_sum():
    ms = [member(1, family_id=5), member(2, family_id=5, birth_date=date(2015, 3, 1))]
    c = _family(charges(ms, [BASE, KIDS_BASE, FAMILY], [KIDS], {5: 1}, H1, "month", family_cap=True))
    assert (c.amount_cents, c.family_cents, c.individual_cents, c.capped) == (9500, 12000, 9500, True)
    assert c.member_ids == (1, 2) and c.payer_id == 1


def test_family_cap_leaves_a_cheaper_family_fee():
    ms = [member(i, family_id=5) for i in (1, 2, 3)]  # 3 × 60 = 180 > 120
    c = _family(charges(ms, [BASE, FAMILY], [], {5: 1}, H1, "month", family_cap=True))
    assert (c.amount_cents, c.individual_cents, c.capped, c.over_individual) == (12000, 18000, False, False)


def test_family_cap_per_scope():
    """Base fee and department are compared apart: capped in the department only."""
    swims = ((SWIM, date(2020, 1, 1), None),)
    # base: 3 × 60 = 180 > 120 (family fee stays); swimming: only one swims, 30 < 50 (capped)
    ms = [member(1, family_id=5, departments=swims), member(2, family_id=5), member(3, family_id=5)]
    got = charges(ms, [BASE, FAMILY, SWIM_PERSON, SWIM_FAMILY], [], {5: 1}, H1, "month", family_cap=True)
    assert (_family(got).amount_cents, _family(got).capped) == (12000, False)
    swim = _family(got, SWIM)
    assert (swim.amount_cents, swim.family_cents, swim.individual_cents, swim.capped) == (3000, 5000, 3000, True)


def test_family_cap_with_proration_and_joining_mid_period():
    """The family fee for the months of anyone in it, against each member's own months, each rounded like an
    individual fee."""
    ms = [member(1, family_id=5, joined_on=date(2026, 4, 1)), member(2, family_id=5, joined_on=date(2026, 6, 15))]
    rates = [Rate("person", None, None, 6001, date(2020, 1, 1)), FAMILY]
    c = _family(charges(ms, rates, [], {5: 1}, H1, "month", family_cap=True))
    # family: 3 months of 120 € = 60 €; alone: 3 months of 60.01 € = 30.005 -> 30.01, 1 month 10.0017 -> 10.00
    assert (c.months, c.family_cents, c.individual_cents, c.amount_cents) == (3, 6000, 4001, 4001)
    c = _family(charges(ms, rates, [], {5: 1}, H1, "period", family_cap=True))
    assert (c.family_cents, c.individual_cents, c.amount_cents) == (12000, 12002, 12000)  # every period in full


def test_family_cap_leaves_exempt_members_out():
    """An exempt member is not in the family's fee at all: neither its months nor the individual sum count them."""
    ms = [member(1, family_id=5), member(2, family_id=5, exempt=True)]  # 60 alone; the honorary member is not there
    c = _family(charges(ms, [BASE, FAMILY], [], {5: 1}, H1, "month", family_cap=True))
    assert (c.member_ids, c.individual_cents, c.amount_cents, c.capped) == ((1,), 6000, 6000, True)


def test_family_of_one_and_free_members():
    c = _family(charges([member(1, family_id=5)], [BASE, FAMILY], [], {5: 1}, H1, "month", family_cap=True))
    assert (c.amount_cents, c.capped) == (6000, True)
    # children free alone: the capped family pays nothing, so there is no charge
    ms = [member(1, family_id=5, birth_date=date(2015, 3, 1))]
    rates = [BASE, Rate("person", None, 1, 0, date(2020, 1, 1)), FAMILY]
    free = charges(ms, rates, [KIDS], {5: 1}, H1, "month", family_cap=True)  # kept with 0, so the run can say so
    assert [(c.kind, c.amount_cents, c.capped, c.family_cents) for c in free] == [("family", 0, True, 12000)]
    assert _family(charges(ms, rates, [KIDS], {5: 1}, H1, "month")).individual_cents == 0


def test_family_cap_needs_a_person_rate_to_compare():
    c = _family(charges([member(1, family_id=5)], [FAMILY], [], {5: 1}, H1, "month", family_cap=True))
    assert (c.amount_cents, c.individual_cents, c.capped, c.over_individual) == (12000, None, False, False)


def test_family_cap_decides_before_rounding():
    """Review: a family fee of 100.00 for one month of six is 16.67, two members at 50.00 are 8.33 each (16.66): the
    same money before rounding, so no hint and no cap of one cent."""
    ms = [member(1, family_id=5, joined_on=date(2026, 6, 1)), member(2, family_id=5, joined_on=date(2026, 6, 1))]
    rates = [Rate("person", None, None, 5000, date(2020, 1, 1)), Rate("family", None, None, 10000, date(2020, 1, 1))]
    c = _family(charges(ms, rates, [], {5: 1}, H1, "month", family_cap=True))
    assert (c.family_cents, c.individual_cents, c.over_individual, c.capped, c.amount_cents) == \
        (1667, 1666, False, False, 1667)


def test_family_cap_with_a_member_leaving_mid_period():
    """The one who left pays alone only for their months; the family fee runs as long as anyone belongs."""
    ms = [member(1, family_id=5), member(2, family_id=5, birth_date=date(2015, 3, 1), left_on=date(2026, 2, 10))]
    c = _family(charges(ms, [BASE, KIDS_BASE, FAMILY], [KIDS], {5: 1}, H1, "month", family_cap=True))
    # family 120 for 6 months; alone 60 + 35 × 2/6 = 11.67 -> 71.67
    assert (c.months, c.family_cents, c.individual_cents, c.amount_cents, c.capped) == (6, 12000, 7167, 7167, True)


def test_family_cap_in_a_department_with_proration():
    swims = ((SWIM, date(2026, 4, 1), None),)  # swimming from April: 3 months
    ms = [member(1, family_id=5, departments=swims), member(2, family_id=5, departments=swims)]
    got = charges(ms, [SWIM_PERSON, SWIM_FAMILY], [], {5: 1}, H1, "month", family_cap=True)
    swim = _family(got, SWIM)
    # family 50 × 3/6 = 25; alone 2 × 30 × 3/6 = 30: the family fee stays
    assert (swim.months, swim.family_cents, swim.individual_cents, swim.capped) == (3, 2500, 3000, False)
    ms = [member(1, family_id=5, departments=swims), member(2, family_id=5)]  # one swims: 15 < 25
    swim = _family(charges(ms, [SWIM_PERSON, SWIM_FAMILY], [], {5: 1}, H1, "month", family_cap=True), SWIM)
    assert (swim.member_ids, swim.amount_cents, swim.capped) == ((1,), 1500, True)


def test_family_cap_with_a_category_by_hand():
    pension = Rate("person", None, 2, 2000, date(2020, 1, 1))  # pensioners by hand: 20 €
    ms = [member(1, family_id=5, category_id=2), member(2, family_id=5, category_id=2)]
    c = _family(charges(ms, [BASE, pension, FAMILY], [KIDS, PENSION], {5: 1}, H1, "month", family_cap=True))
    assert (c.individual_cents, c.amount_cents, c.capped) == (4000, 4000, True)


def test_family_cap_without_payer():
    """A family without payer is capped like any other and stays marked (payer None)."""
    ms = [member(1, family_id=5), member(2, family_id=5, birth_date=date(2015, 3, 1))]
    c = _family(charges(ms, [BASE, KIDS_BASE, FAMILY], [KIDS], {5: None}, H1, "month", family_cap=True))
    assert (c.payer_id, c.amount_cents, c.capped) == (None, 9500, True)
