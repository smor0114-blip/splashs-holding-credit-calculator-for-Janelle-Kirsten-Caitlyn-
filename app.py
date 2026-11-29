import os
import sys
import calendar
from datetime import date

import pandas as pd
import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx


def dates_from_month_ranges(month_ranges, year=2027):
    """Expand month/day ranges into date objects for the reference year."""
    return frozenset(
        date(year, month, day)
        for month, ranges in month_ranges.items()
        for first_day, last_day in ranges
        for day in range(first_day, last_day + 1)
    )


CENTRE_CLOSED_DATES = dates_from_month_ranges(
    {
        1: ((1, 10), (26, 26)),
        3: ((8, 8), (26, 31)),
        4: ((1, 1), (25, 25)),
        6: ((14, 14),),
        7: ((6, 11),),
        9: ((27, 30),),
        10: ((1, 3),),
        11: ((2, 2),),
        12: ((22, 31),),
    }
)

SCHOOL_HOLIDAY_DATES = dates_from_month_ranges(
    {
        1: ((11, 25), (27, 27)),
        4: ((2, 11),),
        6: ((26, 30),),
        7: ((1, 5),),
        9: ((20, 26),),
        12: ((20, 21),),
    }
)

DATE_CATEGORY_DATES = {
    "school-holiday": SCHOOL_HOLIDAY_DATES,
}


# Allow the app to start Streamlit automatically when run with python.
if get_script_run_ctx() is None:
    os.execv(
        sys.executable,
        [sys.executable, "-m", "streamlit", "run", __file__],
    )

st.set_page_config(
    page_title="Swimming Credit Calculator",
    layout="wide",
)

st.title("Swimming Credit Calculator")

st.markdown(
    """
    <style>
    div[data-baseweb="input"]:focus-within > div,
    div[data-baseweb="input"] > div:focus-within,
    div[data-baseweb="select"]:focus-within > div,
    div[data-baseweb="select"] > div:focus-within {
        border-color: #344b6b !important;
        box-shadow: 0 0 0 1px #344b6b !important;
        outline: none !important;
    }
    div[data-baseweb="input"] input:focus,
    div[data-baseweb="select"] input:focus {
        outline-color: #344b6b !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

def generate_months(start_date, end_date):
    """Return every (year, month) value that overlaps the selected range."""
    if end_date < start_date:
        return []

    months = []
    year = start_date.year
    month = start_date.month

    while (year, month) <= (end_date.year, end_date.month):
        months.append((year, month))

        if month == 12:
            year += 1
            month = 1
        else:
            month += 1

    return months


def highlighted_dates(start_date, end_date):
    """Return the set of dates in the cancellation period."""
    if end_date < start_date:
        return set()

    return {
        date.fromordinal(day)
        for day in range(start_date.toordinal(), end_date.toordinal() + 1)
    }


def is_eligible_lesson_date(day, credit_school_holiday, credit_centre_closed):
    """Check whether a scheduled lesson date qualifies under the selected rules."""
    is_centre_closed = day in CENTRE_CLOSED_DATES
    is_school_holiday = day in SCHOOL_HOLIDAY_DATES

    if is_centre_closed and is_school_holiday:
        return credit_centre_closed or credit_school_holiday
    if is_centre_closed:
        return credit_centre_closed
    if is_school_holiday:
        return credit_school_holiday
    return True


def scheduled_lesson_dates(year, month, swim_days):
    """Return all dates for the student's regular lesson days in a month."""
    swim_days = set(swim_days)
    return [
        day
        for day in calendar.Calendar(firstweekday=0).itermonthdates(year, month)
        if day.month == month
        and calendar.day_name[day.weekday()] in swim_days
    ]


def calculate_monthly_credits(
    monthly_fee,
    swim_day,
    second_swim_day,
    start_date,
    end_date,
    credit_school_holiday,
    credit_centre_closed,
):
    """Calculate qualifying lessons, lesson values, and credit per month."""
    cancellation_dates = highlighted_dates(start_date, end_date)
    swim_days = (swim_day,) if second_swim_day is None else (
        swim_day,
        second_swim_day,
    )
    monthly_results = []
    total_credit = 0

    for year, month in generate_months(start_date, end_date):
        scheduled_dates = scheduled_lesson_dates(year, month, swim_days)
        eligible_dates = [
            day
            for day in scheduled_dates
            if is_eligible_lesson_date(
                day,
                credit_school_holiday,
                credit_centre_closed,
            )
        ]
        missed_dates = [
            day for day in eligible_dates if day in cancellation_dates
        ]
        # Credit rules affect which dates can be missed, not the monthly lesson count.
        lesson_value = monthly_fee / len(scheduled_dates) if scheduled_dates else 0
        monthly_credit = lesson_value * len(missed_dates)
        total_credit += monthly_credit

        monthly_results.append(
            {
                "Month": f"{calendar.month_name[month]} {year}",
                "Qualifying Lessons": len(scheduled_dates),
                "Lesson Value": lesson_value,
                "Missed Lessons": len(missed_dates),
                "Monthly Credit": monthly_credit,
                "Scheduled Lesson Dates": scheduled_dates,
                "Missed Lesson Dates": missed_dates,
            }
        )

    return monthly_results, total_credit


def date_range_classes(day, previous_day, next_day, dates, class_name):
    """Return styling classes for a date and its position in a date range."""
    if day not in dates:
        return ""

    classes = [class_name]
    if previous_day not in dates:
        classes.append(f"{class_name}-start")
    if next_day not in dates:
        classes.append(f"{class_name}-end")
    return " " + " ".join(classes)


def lesson_date_status(
    day,
    swim_day,
    second_swim_day,
    cancellation_dates,
    credit_school_holiday,
    credit_centre_closed,
):
    """Return whether a scheduled lesson is missed or blocked by a closure."""
    weekday = calendar.day_name[day.weekday()]
    if day not in cancellation_dates or weekday not in {
        swim_day,
        second_swim_day,
    }:
        return None

    if is_eligible_lesson_date(
        day,
        credit_school_holiday,
        credit_centre_closed,
    ):
        return "missed-second" if weekday == second_swim_day else "missed"
    return "exception"


def render_calendar(
    year,
    month,
    cancellation_dates,
    swim_day,
    second_swim_day,
    credit_school_holiday,
    credit_centre_closed,
    selected_dates,
):
    """Render one month calendar inside a Streamlit markdown card."""
    month_name = calendar.month_name[month]
    month_calendar = calendar.Calendar(firstweekday=0)
    weeks = month_calendar.monthdatescalendar(year, month)

    header_cells = "".join(
        f'<div class="calendar-weekday">{day}</div>'
        for day in ("M", "T", "W", "T", "F", "S", "S")
    )

    date_cells = []
    for week in weeks:
        for day_index, day in enumerate(week):
            if day.month != month:
                date_cells.append('<div class="calendar-day empty"></div>')
                continue

            previous_day = week[day_index - 1] if day_index > 0 else None
            next_day = week[day_index + 1] if day_index < 6 else None
            if previous_day is not None and previous_day.month != month:
                previous_day = None
            if next_day is not None and next_day.month != month:
                next_day = None

            day_classes = date_range_classes(
                day,
                previous_day,
                next_day,
                cancellation_dates,
                "cancellation",
            )
            if day in selected_dates:
                day_classes += " table-selected"

            lesson_status = lesson_date_status(
                day,
                swim_day,
                second_swim_day,
                cancellation_dates,
                credit_school_holiday,
                credit_centre_closed,
            )
            for class_name, category_dates in DATE_CATEGORY_DATES.items():
                if day in category_dates:
                    day_classes += f" {class_name}"

            day_content = str(day.day)
            marker_classes = []
            if day in CENTRE_CLOSED_DATES:
                marker_classes.append("centre-closed-marker")
                if lesson_status == "missed":
                    marker_classes.append("credited-lesson-marker")
                elif lesson_status == "missed-second":
                    marker_classes.append("credited-second-lesson-marker")
                elif lesson_status == "exception":
                    marker_classes.append("lesson-exception-marker")
            elif lesson_status == "missed":
                marker_classes.append("missed-lesson-marker")
            elif lesson_status == "missed-second":
                marker_classes.append("missed-second-lesson-marker")
            elif lesson_status == "exception":
                marker_classes.append("lesson-exception-marker")

            if marker_classes:
                day_content = (
                    f'<span class="{" ".join(marker_classes)}">{day.day}</span>'
                )

            date_cells.append(
                f'<div class="calendar-day{day_classes}">{day_content}</div>'
            )

    calendar_grid = "".join(date_cells)

    st.markdown(
        f"""
        <style>
        .calendar-card {{
            border: 1px solid rgba(49, 51, 63, 0.2);
            border-radius: 12px;
            padding: 14px;
            margin-bottom: 16px;
            background: rgba(255, 255, 255, 0.04);
        }}
        .calendar-title {{
            font-size: 1.1rem;
            font-weight: 650;
            text-align: center;
            margin-bottom: 12px;
        }}
        .calendar-weekdays,
        .calendar-grid {{
            display: grid;
            grid-template-columns: repeat(7, minmax(28px, 1fr));
            gap: 4px;
        }}
        .calendar-grid {{
            column-gap: 0;
        }}
        .calendar-weekdays {{
            margin-bottom: 4px;
        }}
        .calendar-weekday,
        .calendar-day {{
            min-height: 34px;
            display: flex;
            align-items: center;
            justify-content: center;
            text-align: center;
            font-size: 0.85rem;
        }}
        .calendar-weekday {{
            font-weight: 700;
        }}
        .calendar-day {{
            border-radius: 6px;
        }}
        .calendar-day.table-selected {{
            position: relative;
            z-index: 1;
            outline: 2px solid #293247;
            outline-offset: -2px;
        }}
        .calendar-day.cancellation {{
            background: #eef0f4;
            font-weight: 700;
            border-radius: 0;
        }}
        .calendar-day.school-holiday {{
            color: #6b9fce;
        }}
        .centre-closed-marker {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            min-width: 1.3em;
            min-height: 1.3em;
            padding: 0.1em 0.3em;
            border-radius: 5px;
            background: #7651a8;
            color: white;
            box-sizing: border-box;
        }}
        .missed-lesson-marker {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            min-width: 1.3em;
            min-height: 1.3em;
            padding: 0.1em 0.3em;
            border-radius: 5px;
            background: #3f85c5;
            color: white;
            box-sizing: border-box;
        }}
        .missed-second-lesson-marker {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            min-width: 1.3em;
            min-height: 1.3em;
            padding: 0.1em 0.3em;
            border-radius: 5px;
            background: #267a3e;
            color: white;
            box-sizing: border-box;
        }}
        .lesson-exception-marker {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            min-width: 1.3em;
            min-height: 1.3em;
            padding: 0.1em 0.3em;
            color: #d99032;
            box-sizing: border-box;
        }}
        .credited-lesson-marker {{
            outline: 3px solid #3f85c5;
            outline-offset: 1px;
        }}
        .credited-second-lesson-marker {{
            outline: 3px solid #267a3e;
            outline-offset: 1px;
        }}
        .calendar-day.cancellation-start {{
            border-top-left-radius: 6px;
            border-bottom-left-radius: 6px;
        }}
        .calendar-day.cancellation-end {{
            border-top-right-radius: 6px;
            border-bottom-right-radius: 6px;
        }}
        .calendar-day.empty {{
            visibility: hidden;
        }}
        </style>
        <div class="calendar-card">
            <div class="calendar-title">{month_name} {year}</div>
            <div class="calendar-weekdays">{header_cells}</div>
            <div class="calendar-grid">{calendar_grid}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


input_column, summary_column = st.columns([0.9, 1.1], gap="large")

with input_column:
    with st.container(border=True):
        st.subheader("Calculator Inputs")
        monthly_fee = st.number_input(
            "Monthly Fee ($)",
            min_value=0,
            value=100,
            step=1,
        )

        swim_day_options = [
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday",
        ]
        swim_day = st.selectbox("Swim Day", swim_day_options)
        second_swim_day_option = st.selectbox(
            "Second Swim Day (Optional)",
            [
                "None",
                *[
                    day
                    for day in swim_day_options
                    if day != swim_day
                ],
            ],
            key=f"second_swim_day_{swim_day}",
        )
        second_swim_day = (
            None if second_swim_day_option == "None" else second_swim_day_option
        )

        cancellation_start = st.date_input(
            "Cancellation Start Date",
            value=date.today(),
        )

        cancellation_end = st.date_input(
            "Cancellation End Date",
            value=date.today(),
        )

        credit_school_holiday = st.checkbox(
            "Credit School Holiday Lessons",
            value=True,
        )

        credit_centre_closed = st.checkbox(
            "Credit Centre Closed Lessons",
            value=True,
        )

        calculate_clicked = st.button(
            "Calculate Credit",
            type="primary",
            use_container_width=True,
            key="calculate_credit_button",
        )

date_range_valid = cancellation_end >= cancellation_start
current_inputs = (
    monthly_fee,
    swim_day,
    second_swim_day,
    cancellation_start,
    cancellation_end,
    credit_school_holiday,
    credit_centre_closed,
)

if calculate_clicked and date_range_valid:
    calculated_monthly_results, calculated_total_credit = calculate_monthly_credits(
        *current_inputs
    )
    st.session_state["calculation_result"] = {
        "inputs": current_inputs,
        "monthly_results": calculated_monthly_results,
        "total_credit": calculated_total_credit,
    }

saved_calculation = st.session_state.get("calculation_result")
has_calculated = (
    date_range_valid
    and saved_calculation is not None
    and saved_calculation["inputs"] == current_inputs
)

if has_calculated:
    monthly_results = saved_calculation["monthly_results"]
    total_credit = saved_calculation["total_credit"]
else:
    monthly_results = []
    total_credit = 0

total_missed_lessons = sum(
    result["Missed Lessons"] for result in monthly_results
)
selected_calendar_dates = set()

with summary_column:
    with st.container(border=True):
        st.subheader("Credit Summary")

        if not date_range_valid:
            st.error(
                "The Cancellation End Date cannot be before the Cancellation Start Date."
            )

        if has_calculated and date_range_valid:
            first_metric, second_metric = st.columns(2)
            first_metric.metric("Total Credit", f"${total_credit:.2f}")
            second_metric.metric("Total Lessons Missed", total_missed_lessons)
        else:
            first_metric, second_metric = st.columns(2)
            first_metric.metric("Total Credit", "—")
            second_metric.metric("Total Lessons Missed", "—")

        st.caption(
            "Swim Days: "
            f"{swim_day}"
            f"{f' and {second_swim_day}' if second_swim_day else ''}"
        )
        st.caption(
            "Credit School Holiday Lessons: "
            f"{'Yes' if credit_school_holiday else 'No'}"
        )
        st.caption(
            "Credit Centre Closed Lessons: "
            f"{'Yes' if credit_centre_closed else 'No'}"
        )

    st.subheader("Detailed Monthly Breakdown")
    if has_calculated and date_range_valid:
        displayed_results = [
            {
                "Month": result["Month"],
                "Qualifying Lessons": result["Qualifying Lessons"],
                "Missed Lessons": result["Missed Lessons"],
                "Lesson Value": f"${result['Lesson Value']:.2f}",
                "Monthly Credit": f"${result['Monthly Credit']:.2f}",
            }
            for result in monthly_results
        ]
        styled_results = (
            pd.DataFrame(displayed_results)
            .style.set_properties(**{"font-size": "16px"})
        )
        table_selection = st.dataframe(
            styled_results,
            hide_index=True,
            use_container_width=True,
            height=190,
            row_height=36,
            on_select="rerun",
            selection_mode="single-cell",
            key=f"monthly_breakdown_{hash(current_inputs)}",
        )

        if table_selection.selection.cells:
            row_index, column_name = table_selection.selection.cells[-1]
            if row_index < len(monthly_results):
                selected_result = monthly_results[row_index]
                if column_name == "Qualifying Lessons":
                    selected_calendar_dates = set(
                        selected_result["Scheduled Lesson Dates"]
                    )
                elif column_name == "Missed Lessons":
                    selected_calendar_dates = set(
                        selected_result["Missed Lesson Dates"]
                    )
    else:
        st.caption("Click Calculate Credit to display the monthly breakdown.")

st.subheader("Calendar View")

st.markdown(
    """
    <style>
    .calendar-key {
        display: flex;
        flex-wrap: wrap;
        gap: 10px 18px;
        align-items: center;
        margin: 0 0 16px;
    }
    .calendar-key-item {
        display: flex;
        align-items: center;
        gap: 7px;
        white-space: nowrap;
    }
    .calendar-key-sample {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        min-width: 24px;
        height: 24px;
        padding: 0 5px;
        border-radius: 5px;
        font-weight: 700;
        box-sizing: border-box;
    }
    .key-cancellation {
        background: #eef0f4;
    }
    .key-centre-closed {
        background: #7651a8;
        color: white;
    }
    .key-school-holiday {
        color: #6b9fce;
    }
    .key-missed-lesson {
        background: #3f85c5;
        color: white;
    }
    .key-second-missed-lesson {
        background: #267a3e;
        color: white;
    }
    .key-lesson-exception {
        color: #d99032;
    }
    </style>
    <div class="calendar-key">
        <div class="calendar-key-item">
            <span class="calendar-key-sample key-cancellation">1</span>
            <span>Cancellation Period</span>
        </div>
        <div class="calendar-key-item">
            <span class="calendar-key-sample key-centre-closed">1</span>
            <span>Centre Closed</span>
        </div>
        <div class="calendar-key-item">
            <span class="calendar-key-sample key-school-holiday">1</span>
            <span>School Holiday</span>
        </div>
        <div class="calendar-key-item">
            <span class="calendar-key-sample key-missed-lesson">1</span>
            <span>First Swim Day Missed Lesson</span>
        </div>
        <div class="calendar-key-item">
            <span class="calendar-key-sample key-second-missed-lesson">1</span>
            <span>Second Swim Day Missed Lesson</span>
        </div>
        <div class="calendar-key-item">
            <span class="calendar-key-sample key-lesson-exception">1</span>
            <span>Lesson on Holiday/Closed Day</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

if not date_range_valid:
    st.info("Calendars are unavailable until the date range is valid.")
else:
    cancellation_dates = highlighted_dates(cancellation_start, cancellation_end)
    months = generate_months(cancellation_start, cancellation_end)

    for row_start in range(0, len(months), 3):
        row_months = months[row_start:row_start + 3]
        month_columns = st.columns(len(row_months))

        for month_column, (year, month) in zip(month_columns, row_months):
            with month_column:
                render_calendar(
                    year,
                    month,
                    cancellation_dates,
                    swim_day,
                    second_swim_day,
                    credit_school_holiday,
                    credit_centre_closed,
                    selected_calendar_dates,
                )
