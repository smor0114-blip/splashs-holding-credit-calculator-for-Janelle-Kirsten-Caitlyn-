import os
import sys
import calendar
from datetime import date, datetime
from decimal import Decimal
from html import escape as html_escape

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


def parse_date_text(value):
    """Parse a date pasted as day/month/year or in ISO year-month-day form."""
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None

    for date_format in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(value, date_format).date()
        except ValueError:
            continue

    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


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
) | dates_from_month_ranges(
    {12: ((22, 31),)},
    year=2026,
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

PUBLIC_HOLIDAY_NAMES_2027 = {
    date(2027, 1, 1): "New Year's Day",
    date(2027, 1, 26): "Australia Day",
    date(2027, 3, 8): "Labour Day",
    date(2027, 3, 26): "Good Friday",
    date(2027, 3, 27): "Easter Saturday",
    date(2027, 3, 28): "Easter Sunday",
    date(2027, 3, 29): "Easter Monday",
    date(2027, 4, 25): "Anzac Day",
    date(2027, 6, 14): "King's Birthday",
    date(2027, 11, 2): "Melbourne Cup Day",
    date(2027, 12, 27): "Christmas Day Holiday",
    date(2027, 12, 28): "Boxing Day Holiday",
}
PUBLIC_HOLIDAY_DATES_2027 = frozenset(PUBLIC_HOLIDAY_NAMES_2027)
PUBLIC_HOLIDAY_CREDIT_EXCLUDED_NAMES = frozenset(
    {
        "New Year's Day",
        "Christmas Day Holiday",
        "Boxing Day Holiday",
    }
)
PUBLIC_HOLIDAY_CREDIT_EXCLUDED_DATES = frozenset(
    day
    for day, holiday_name in PUBLIC_HOLIDAY_NAMES_2027.items()
    if holiday_name in PUBLIC_HOLIDAY_CREDIT_EXCLUDED_NAMES
)
PUBLIC_HOLIDAY_CREDIT_LABEL = (
    "Credit Public Holidays (excludes Christmas, Boxing Day, and New Year's Day)"
)

DATE_CATEGORY_DATES = {
    "school-holiday": SCHOOL_HOLIDAY_DATES,
}
CREDIT_SETTING_WIDGET_KEYS = {
    "school": "credit_school_holiday_widget",
    "centre": "credit_centre_closed_widget",
    "public": "credit_public_holiday_widget",
}
CREDIT_SETTINGS_DEFAULTS_KEY = "credit_setting_defaults"
MANUAL_CREDIT_EXCLUSIONS_KEY = "manual_credit_exclusions"
MANUAL_CREDIT_INCLUSIONS_KEY = "manual_credit_inclusions"
CUSTOM_CREDIT_KEY = "custom_credit_enabled"
CUSTOM_CREDIT_CHANGED_KEY = "custom_credit_changed"
CANCELLATION_START_TEXT_KEY = "cancellation_start_date_text"
CANCELLATION_END_TEXT_KEY = "cancellation_end_date_text"
CANCELLATION_START_PICKER_KEY = "cancellation_start_calendar"
CANCELLATION_END_PICKER_KEY = "cancellation_end_calendar"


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
    div[data-testid="stDataFrame"] button[aria-label="Download as CSV"],
    div[data-testid="stDataFrame"] button[title="Download as CSV"] {
        display: none !important;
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


def is_eligible_lesson_date(
    day,
    credit_school_holiday,
    credit_centre_closed,
    credit_public_holiday,
    public_holiday_dates,
):
    """Check whether a scheduled lesson date qualifies under the selected rules."""
    is_centre_closed = day in CENTRE_CLOSED_DATES
    is_school_holiday = day in SCHOOL_HOLIDAY_DATES
    is_public_holiday = day in public_holiday_dates

    if is_public_holiday:
        return (
            credit_public_holiday
            and day not in PUBLIC_HOLIDAY_CREDIT_EXCLUDED_DATES
        )
    if not (is_centre_closed or is_school_holiday):
        return True

    return (
        is_centre_closed and credit_centre_closed
        or is_school_holiday and credit_school_holiday
    )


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
    credit_public_holiday,
    public_holiday_dates,
    manual_excluded_dates=frozenset(),
    manual_included_dates=frozenset(),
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
            if day in manual_included_dates
            or (
                day not in manual_excluded_dates
                and is_eligible_lesson_date(
                    day,
                    credit_school_holiday,
                    credit_centre_closed,
                    credit_public_holiday,
                    public_holiday_dates,
                )
            )
        ]
        missed_dates = [
            day for day in eligible_dates if day in cancellation_dates
        ]
        public_holiday_missed_dates = [
            day
            for day in missed_dates
            if day in public_holiday_dates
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
                "Public Holiday Lessons": len(public_holiday_missed_dates),
                "Monthly Credit": monthly_credit,
                "Scheduled Lesson Dates": scheduled_dates,
                "Missed Lesson Dates": missed_dates,
                "Public Holiday Lesson Dates": public_holiday_missed_dates,
            }
        )

    return monthly_results, total_credit


def pdf_literal(value):
    """Return text escaped for a PDF literal string."""
    encoded = str(value).encode("cp1252", "replace")
    encoded = encoded.replace(b"\\", b"\\\\")
    encoded = encoded.replace(b"(", b"\\(").replace(b")", b"\\)")
    encoded = encoded.replace(b"\r", b" ").replace(b"\n", b" ")
    return b"(" + encoded + b")"


def create_monthly_breakdown_pdf(rows, summary_lines, grand_total_lines=()):
    """Create a small paginated PDF report without external PDF dependencies."""
    page_width = 842
    page_height = 595
    row_height = 23
    header_height = 34
    rows_per_page = 14
    headers = list(rows[0]) if rows else [
        "Month",
        "Qualifying Lessons",
        "Public Holiday Lessons Credited",
        "Missed Lessons Credited",
        "Lesson Value",
        "Monthly Credit",
    ]
    table_rows = list(rows)
    if table_rows:
        total_row = {
            headers[0]: (
                "TOTAL PER STUDENT"
                if "Monthly Credit per Student" in headers
                else "TOTAL"
            )
        }
        for header in headers[1:]:
            if header in {"Lesson Value", "Lesson Value per Student"}:
                total_row[header] = "—"
            elif header in {"Monthly Credit", "Monthly Credit per Student"}:
                total = sum(
                    Decimal(str(row[header]).replace("$", "").replace(",", ""))
                    for row in table_rows
                )
                total_row[header] = f"${total:.2f}"
            else:
                total_row[header] = sum(row[header] for row in table_rows)
        table_rows.append(total_row)

    column_widths = [124, 112, 178, 130, 92, 118]
    table_width = sum(column_widths)
    table_x = (page_width - table_width) / 2
    page_count = max(1, (len(table_rows) + rows_per_page - 1) // rows_per_page)
    page_objects = []
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [] /Count 0 >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    ]

    for page_index in range(page_count):
        page_rows = table_rows[
            page_index * rows_per_page:(page_index + 1) * rows_per_page
        ]
        commands = []

        def draw_text(x, y, text, size=9, bold=False, color="0.16 0.18 0.23"):
            font = "F2" if bold else "F1"
            command = (
                f"{color} rg BT /{font} {size} Tf "
                f"1 0 0 1 {x:.2f} {y:.2f} Tm "
            ).encode("ascii")
            commands.append(command + pdf_literal(text) + b" Tj ET")

        def draw_rect(x, y, width, height, color):
            commands.append(
                f"{color} rg {x:.2f} {y:.2f} {width:.2f} {height:.2f} re f"
                .encode("ascii")
            )

        def draw_line(x1, y1, x2, y2):
            commands.append(
                f"0.82 0.84 0.88 RG 0.5 w "
                f"{x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S"
                .encode("ascii")
            )

        draw_text(36, 559, "Cancelled Lessons Credit", size=17, bold=True)
        if page_index == 0:
            for line_index, line in enumerate(summary_lines):
                draw_text(36, 536 - line_index * 15, line, size=9)
            table_top = 450 - max(0, len(summary_lines) - 6) * 15
        else:
            draw_text(36, 536, "Monthly Breakdown (continued)", size=11, bold=True)
            table_top = 510

        header_bottom = table_top - header_height
        table_bottom = header_bottom - len(page_rows) * row_height
        draw_rect(table_x, header_bottom, table_width, header_height, "0.20 0.28 0.42")

        x = table_x
        for header, column_width in zip(headers, column_widths):
            header_lines = {
                "Missed Lessons Credited per Student": (
                    "Missed Lessons Credited",
                    "per Student",
                ),
                "Lesson Value per Student": ("Lesson Value", "per Student"),
                "Monthly Credit per Student": (
                    "Monthly Credit",
                    "per Student",
                ),
            }.get(header, (header,))
            if len(header_lines) == 1:
                draw_text(
                    x + 6,
                    header_bottom + 13,
                    header_lines[0],
                    size=8,
                    bold=True,
                    color="1 1 1",
                )
            else:
                for line_index, line in enumerate(header_lines):
                    draw_text(
                        x + 6,
                        header_bottom + 21 - line_index * 12,
                        line,
                        size=8,
                        bold=True,
                        color="1 1 1",
                    )
            x += column_width

        for row_index, row in enumerate(page_rows):
            row_top = header_bottom - row_index * row_height
            row_bottom = row_top - row_height
            is_total_row = (
                bool(rows)
                and page_index == page_count - 1
                and row_index == len(page_rows) - 1
            )
            fill = (
                "0.88 0.90 0.94"
                if is_total_row
                else "1 1 1"
                if row_index % 2 == 0
                else "0.96 0.97 0.98"
            )
            draw_rect(table_x, row_bottom, table_width, row_height, fill)

            x = table_x
            for column_index, (header, column_width) in enumerate(
                zip(headers, column_widths)
            ):
                value = str(row.get(header, ""))
                if column_index == 0:
                    text_x = x + 6
                else:
                    text_x = x + column_width - 7 - len(value) * 4.7
                draw_text(
                    text_x,
                    row_bottom + 8,
                    value,
                    size=9,
                    bold=is_total_row,
                )
                x += column_width

        draw_line(table_x, table_top, table_x + table_width, table_top)
        draw_line(table_x, header_bottom, table_x + table_width, header_bottom)
        for boundary in range(1, len(page_rows) + 1):
            y = header_bottom - boundary * row_height
            draw_line(table_x, y, table_x + table_width, y)

        x = table_x
        draw_line(x, table_top, x, table_bottom)
        for column_width in column_widths:
            x += column_width
            draw_line(x, table_top, x, table_bottom)

        if grand_total_lines and page_index == page_count - 1:
            for line_index, line in enumerate(grand_total_lines):
                draw_text(
                    table_x,
                    table_bottom - 15 - line_index * 14,
                    line,
                    size=10 if line_index == len(grand_total_lines) - 1 else 9,
                    bold=line_index == len(grand_total_lines) - 1,
                )

        draw_text(
            page_width - 74,
            24,
            f"Page {page_index + 1} of {page_count}",
            size=8,
            color="0.4 0.42 0.47",
        )

        content = b"\n".join(commands)
        content_object = (
            b"<< /Length "
            + str(len(content)).encode("ascii")
            + b" >>\nstream\n"
            + content
            + b"\nendstream"
        )
        content_object_id = len(objects) + 1
        objects.append(content_object)
        page_object_id = len(objects) + 1
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_width} {page_height}] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                f"/Contents {content_object_id} 0 R >>"
            ).encode("ascii")
        )
        page_objects.append(page_object_id)

    objects[1] = (
        f"<< /Type /Pages /Kids "
        f"[{' '.join(f'{page_id} 0 R' for page_id in page_objects)}] "
        f"/Count {page_count} >>"
    ).encode("ascii")

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for object_id, pdf_object in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{object_id} 0 obj\n".encode("ascii"))
        pdf.extend(pdf_object)
        pdf.extend(b"\nendobj\n")

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF"
        ).encode("ascii")
    )
    return bytes(pdf)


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
    credit_public_holiday,
    public_holiday_dates,
    manual_excluded_dates=frozenset(),
    manual_included_dates=frozenset(),
):
    """Return whether a scheduled lesson is missed or blocked by a closure."""
    weekday = calendar.day_name[day.weekday()]
    if day not in cancellation_dates or weekday not in {
        swim_day,
        second_swim_day,
    }:
        return None

    if day in manual_excluded_dates:
        return "manual-excluded"
    if day in manual_included_dates:
        return (
            "manual-included-second"
            if weekday == second_swim_day
            else "manual-included"
        )

    if is_eligible_lesson_date(
        day,
        credit_school_holiday,
        credit_centre_closed,
        credit_public_holiday,
        public_holiday_dates,
    ):
        return "missed-second" if weekday == second_swim_day else "missed"
    return "exception"


def calendar_day_tooltip(
    day,
    cancellation_dates,
    swim_day,
    second_swim_day,
    lesson_status,
    public_holiday_names,
    manual_credit_inclusions=frozenset(),
):
    """Describe calendar events and lesson status for a date."""
    tooltip_lines = [f"{day.strftime('%A, %B')} {day.day}, {day.year}"]
    if day in cancellation_dates:
        tooltip_lines.append("Cancellation Period")
    if day in CENTRE_CLOSED_DATES:
        tooltip_lines.append("Centre Closed")
    if day in SCHOOL_HOLIDAY_DATES:
        tooltip_lines.append("School Holidays")
    if day in public_holiday_names:
        tooltip_lines.append(
            f"Public Holiday - Centre Closed: {public_holiday_names[day]}"
        )

    weekday = calendar.day_name[day.weekday()]
    if weekday == second_swim_day:
        lesson_label = "Second Swim Day Lesson"
    elif weekday == swim_day:
        lesson_label = "First Swim Day Lesson"
    else:
        lesson_label = None

    if lesson_label:
        if day not in cancellation_dates:
            lesson_description = "Scheduled, not cancelled"
        elif lesson_status == "manual-excluded":
            lesson_description = "Manually excluded from credit"
        elif day in manual_credit_inclusions:
            lesson_description = "Manually credited"
        elif lesson_status in {"missed", "missed-second"}:
            lesson_description = "Credited"
        else:
            lesson_description = "Not credited"
        tooltip_lines.append(f"{lesson_label}: {lesson_description}")

    return "\n".join(tooltip_lines)


def update_credit_setting_default(category):
    settings = st.session_state[CREDIT_SETTINGS_DEFAULTS_KEY]
    widget_key = CREDIT_SETTING_WIDGET_KEYS[category]
    settings[category] = bool(st.session_state[widget_key])


def update_calendar_date_from_text(text_key, picker_key):
    date_value = parse_date_text(st.session_state[text_key])
    st.session_state[picker_key] = date_value
    if date_value is not None:
        st.session_state[text_key] = date_value.strftime("%d/%m/%Y")


def update_date_text_from_calendar(text_key, picker_key):
    date_value = st.session_state[picker_key]
    st.session_state[text_key] = (
        date_value.strftime("%d/%m/%Y") if date_value is not None else ""
    )


def clear_custom_credit_overrides():
    if st.session_state[CUSTOM_CREDIT_KEY]:
        return

    exclusions = st.session_state[MANUAL_CREDIT_EXCLUSIONS_KEY]
    inclusions = st.session_state[MANUAL_CREDIT_INCLUSIONS_KEY]
    if not exclusions and not inclusions:
        return

    st.session_state[MANUAL_CREDIT_EXCLUSIONS_KEY] = {}
    st.session_state[MANUAL_CREDIT_INCLUSIONS_KEY] = {}
    settings = st.session_state[CREDIT_SETTINGS_DEFAULTS_KEY]
    for category, widget_key in CREDIT_SETTING_WIDGET_KEYS.items():
        st.session_state[widget_key] = settings[category]
    st.session_state[CUSTOM_CREDIT_CHANGED_KEY] = True


def toggle_manual_lesson_credit(day, category, automatically_eligible):
    exclusions = dict(st.session_state[MANUAL_CREDIT_EXCLUSIONS_KEY])
    inclusions = dict(st.session_state[MANUAL_CREDIT_INCLUSIONS_KEY])
    settings = st.session_state[CREDIT_SETTINGS_DEFAULTS_KEY]

    if day in exclusions:
        category = exclusions.pop(day)
        if category and category not in exclusions.values():
            widget_key = CREDIT_SETTING_WIDGET_KEYS[category]
            st.session_state[widget_key] = settings[category]
    elif day in inclusions:
        inclusions.pop(day)
    elif automatically_eligible:
        exclusions[day] = category
        if category:
            widget_key = CREDIT_SETTING_WIDGET_KEYS[category]
            st.session_state[widget_key] = False
    else:
        inclusions[day] = category

    st.session_state[MANUAL_CREDIT_EXCLUSIONS_KEY] = exclusions
    st.session_state[MANUAL_CREDIT_INCLUSIONS_KEY] = inclusions
    st.session_state[CUSTOM_CREDIT_KEY] = bool(exclusions or inclusions)
    st.session_state[CUSTOM_CREDIT_CHANGED_KEY] = True


def event_category_for_date(day, public_holiday_dates):
    if day in public_holiday_dates:
        return "public"
    if day in CENTRE_CLOSED_DATES:
        return "centre"
    if day in SCHOOL_HOLIDAY_DATES:
        return "school"
    return None


def render_calendar(
    year,
    month,
    cancellation_dates,
    swim_day,
    second_swim_day,
    credit_school_holiday,
    credit_centre_closed,
    credit_public_holiday,
    public_holiday_dates,
    public_holiday_names,
    selected_dates,
    manual_credit_exclusions,
    manual_credit_inclusions,
):
    """Render a month calendar with customizable scheduled lesson dates."""
    month_name = calendar.month_name[month]
    month_calendar = calendar.Calendar(firstweekday=0)
    weeks = month_calendar.monthdatescalendar(year, month)
    container_key = f"calendar_{year}_{month}"
    st.markdown(
        f"""
        <style>
        .st-key-{container_key} [data-testid="stHorizontalBlock"] {{
            gap: 0 !important;
        }}
        .st-key-{container_key} [data-testid="stVerticalBlock"] {{
            gap: 0.25rem;
        }}
        .calendar-title {{
            font-size: 1.1rem;
            font-weight: 650;
            text-align: center;
            margin-bottom: 8px;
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
        .calendar-day.empty {{
            visibility: hidden;
        }}
        .calendar-day[data-tooltip] {{
            position: relative;
        }}
        .calendar-day[data-tooltip]:hover {{
            z-index: 10;
        }}
        .calendar-day[data-tooltip]::after {{
            content: attr(data-tooltip);
            position: absolute;
            left: 50%;
            bottom: calc(100% + 8px);
            z-index: 20;
            width: max-content;
            max-width: 240px;
            padding: 6px 9px;
            border-radius: 6px;
            background: #293247;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
            color: white;
            font-size: 0.75rem;
            font-weight: 500;
            line-height: 1.3;
            text-align: center;
            white-space: pre-line;
            transform: translateX(-50%);
            opacity: 0;
            visibility: hidden;
            pointer-events: none;
            transition: opacity 0.06s ease;
        }}
        .calendar-day[data-tooltip]:hover::after {{
            opacity: 1;
            visibility: visible;
        }}
        .calendar-day.tooltip-first-column[data-tooltip]:hover::after {{
            left: 0;
            transform: none;
        }}
        .calendar-day.tooltip-last-column[data-tooltip]:hover::after {{
            right: 0;
            left: auto;
            transform: none;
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
            background: #d64545;
            color: white;
            box-sizing: border-box;
        }}
        .public-holiday-marker {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            min-width: 1.3em;
            min-height: 1.3em;
            padding: 0.1em 0.3em;
            border-radius: 5px;
            background: #d95791;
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
            box-shadow: inset 0 0 0 4px #3f85c5;
        }}
        .credited-second-lesson-marker {{
            box-shadow: inset 0 0 0 4px #267a3e;
        }}
        .calendar-day.cancellation-start {{
            border-top-left-radius: 6px;
            border-bottom-left-radius: 6px;
        }}
        .calendar-day.cancellation-end {{
            border-top-right-radius: 6px;
            border-bottom-right-radius: 6px;
        }}
        .st-key-{container_key} div[data-testid="stPopover"] {{
            width: 100%;
        }}
        .st-key-{container_key} div[data-testid="stPopover"]
        button[data-testid="stPopoverButton"] {{
            width: 100% !important;
            height: 34px !important;
            min-height: 34px !important;
            padding: 0 !important;
            border: 0 !important;
            box-shadow: none !important;
            color: #303344;
            font-size: 0.85rem;
            font-weight: 700;
        }}
        .st-key-{container_key} div[data-testid="stPopover"]
        button[data-testid="stPopoverButton"]
        [data-testid="stMarkdownContainer"] p {{
            margin: 0;
            font-size: 0.85rem;
            font-weight: 700;
            line-height: 1;
        }}
        .st-key-{container_key} button[data-testid="stPopoverButton"]
        [data-testid="stIconMaterial"] {{
            display: none;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )

    popover_style_rules = []
    with st.container(border=True, key=container_key, gap="small"):
        st.markdown(
            f'<div class="calendar-title">{month_name} {year}</div>',
            unsafe_allow_html=True,
        )
        weekday_columns = st.columns(7, gap=None)
        for column, weekday in zip(
            weekday_columns,
            ("M", "T", "W", "T", "F", "S", "S"),
        ):
            with column:
                st.markdown(
                    f'<div class="calendar-weekday">{weekday}</div>',
                    unsafe_allow_html=True,
                )

        for week in weeks:
            day_columns = st.columns(7, gap=None)
            for day_index, (column, day) in enumerate(zip(day_columns, week)):
                with column:
                    if day.month != month:
                        st.markdown(
                            '<div class="calendar-day empty"></div>',
                            unsafe_allow_html=True,
                        )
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
                    if day_index == 0:
                        day_classes += " tooltip-first-column"
                    elif day_index == 6:
                        day_classes += " tooltip-last-column"
                    if day in selected_dates:
                        day_classes += " table-selected"

                    lesson_status = lesson_date_status(
                        day,
                        swim_day,
                        second_swim_day,
                        cancellation_dates,
                        credit_school_holiday,
                        credit_centre_closed,
                        credit_public_holiday,
                        public_holiday_dates,
                        manual_credit_exclusions,
                        manual_credit_inclusions,
                    )
                    for class_name, category_dates in DATE_CATEGORY_DATES.items():
                        if day in category_dates:
                            day_classes += f" {class_name}"

                    marker_classes = []
                    if day in public_holiday_dates:
                        marker_classes.append("public-holiday-marker")
                        if lesson_status in {"missed", "manual-included"}:
                            marker_classes.append("credited-lesson-marker")
                        elif lesson_status in {
                            "missed-second",
                            "manual-included-second",
                        }:
                            marker_classes.append("credited-second-lesson-marker")
                        elif lesson_status in {"exception", "manual-excluded"}:
                            marker_classes.append("lesson-exception-marker")
                    elif day in CENTRE_CLOSED_DATES:
                        marker_classes.append("centre-closed-marker")
                        if lesson_status in {"missed", "manual-included"}:
                            marker_classes.append("credited-lesson-marker")
                        elif lesson_status in {
                            "missed-second",
                            "manual-included-second",
                        }:
                            marker_classes.append("credited-second-lesson-marker")
                        elif lesson_status in {"exception", "manual-excluded"}:
                            marker_classes.append("lesson-exception-marker")
                    elif lesson_status in {"missed", "manual-included"}:
                        marker_classes.append("missed-lesson-marker")
                    elif lesson_status in {
                        "missed-second",
                        "manual-included-second",
                    }:
                        marker_classes.append("missed-second-lesson-marker")
                    elif lesson_status in {"exception", "manual-excluded"}:
                        marker_classes.append("lesson-exception-marker")

                    day_content = str(day.day)
                    if marker_classes:
                        day_content = (
                            f'<span class="{" ".join(marker_classes)}">'
                            f'{day.day}</span>'
                        )

                    tooltip_text = calendar_day_tooltip(
                        day,
                        cancellation_dates,
                        swim_day,
                        second_swim_day,
                        lesson_status,
                        public_holiday_names,
                        manual_credit_inclusions,
                    )
                    if lesson_status in {
                        "missed",
                        "missed-second",
                        "manual-excluded",
                        "manual-included",
                        "manual-included-second",
                        "exception",
                    }:
                        popover_key = f"lesson_popover_{day:%Y_%m_%d}"
                        action_key = f"toggle_lesson_credit_{day:%Y_%m_%d}"
                        marker_background = (
                            "#d95791"
                            if day in public_holiday_dates
                            else "#d64545"
                            if day in CENTRE_CLOSED_DATES
                            else "#267a3e"
                            if lesson_status in {
                                "missed-second",
                                "manual-included-second",
                            }
                            else "#3f85c5"
                            if lesson_status in {"missed", "manual-included"}
                            else "transparent"
                        )
                        marker_color = (
                            "white"
                            if marker_background != "transparent"
                            else "#d99032"
                            if lesson_status in {"exception", "manual-excluded"}
                            else "#6b9fce"
                            if day in SCHOOL_HOLIDAY_DATES
                            else "#303344"
                        )
                        marker_shadow = (
                            "inset 0 0 0 4px #293247"
                            if day in selected_dates
                            else "inset 0 0 0 4px #267a3e"
                            if (
                                day in public_holiday_dates
                                or day in CENTRE_CLOSED_DATES
                            )
                            and lesson_status in {
                                "missed-second",
                                "manual-included-second",
                            }
                            else "inset 0 0 0 4px #3f85c5"
                            if (
                                day in public_holiday_dates
                                or day in CENTRE_CLOSED_DATES
                            )
                            and lesson_status in {"missed", "manual-included"}
                            else "inset 0 0 0 4px #d99032"
                            if lesson_status in {"exception", "manual-excluded"}
                            else "none"
                        )
                        marker_size = (
                            "1.7em" if marker_shadow != "none" else "1.3em"
                        )
                        marker_padding = (
                            "0.15em 0.4em"
                            if marker_shadow != "none"
                            else "0.1em 0.3em"
                        )
                        marker_font_size = (
                            "0.95rem" if marker_shadow != "none" else "0.85rem"
                        )
                        left_radius = (
                            "6px"
                            if day in cancellation_dates
                            and previous_day not in cancellation_dates
                            else "0"
                        )
                        right_radius = (
                            "6px"
                            if day in cancellation_dates
                            and next_day not in cancellation_dates
                            else "0"
                        )
                        popover_style_rules.append(
                            f"""
                            .st-key-{popover_key} div[data-testid="stPopover"]
                            button[data-testid="stPopoverButton"] {{
                                position: relative;
                                z-index: 1;
                                background: {
                                    '#eef0f4'
                                    if day in cancellation_dates
                                    else 'transparent'
                                } !important;
                                border-top-left-radius: {left_radius} !important;
                                border-bottom-left-radius: {left_radius} !important;
                                border-top-right-radius: {right_radius} !important;
                                border-bottom-right-radius: {right_radius} !important;
                            }}
                            .st-key-{popover_key} div[data-testid="stPopover"]
                            button[data-testid="stPopoverButton"]::after {{
                                content: "View date details and customize this lesson.";
                                position: absolute;
                                z-index: 20;
                                bottom: calc(100% + 8px);
                                left: {
                                    '0'
                                    if day_index == 0
                                    else 'auto'
                                    if day_index == 6
                                    else '50%'
                                };
                                right: {'0' if day_index == 6 else 'auto'};
                                width: max-content;
                                max-width: 240px;
                                padding: 6px 9px;
                                border-radius: 6px;
                                background: white;
                                box-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
                                color: #303344;
                                font-size: 0.75rem;
                                font-weight: 500;
                                line-height: 1.3;
                                text-align: center;
                                white-space: normal;
                                transform: {
                                    'none'
                                    if day_index in {0, 6}
                                    else 'translateX(-50%)'
                                };
                                opacity: 0;
                                visibility: hidden;
                                pointer-events: none;
                                transition:
                                    opacity 0.04s ease,
                                    visibility 0s linear 0.04s;
                            }}
                            .st-key-{popover_key} div[data-testid="stPopover"]
                            button[data-testid="stPopoverButton"]:hover::after,
                            .st-key-{popover_key} div[data-testid="stPopover"]
                            button[data-testid="stPopoverButton"]:focus-visible::after {{
                                opacity: 1;
                                visibility: visible;
                                transition-delay: 0s;
                            }}
                            .st-key-{popover_key} div[data-testid="stPopover"]
                            button[data-testid="stPopoverButton"]
                            [data-testid="stMarkdownContainer"] p {{
                                display: inline-flex;
                                align-items: center;
                                justify-content: center;
                                min-width: {marker_size};
                                min-height: {marker_size};
                                padding: {marker_padding};
                                border-radius: 5px;
                                background: {marker_background};
                                color: {marker_color};
                                font-size: {marker_font_size};
                                box-sizing: border-box;
                                box-shadow: {marker_shadow};
                            }}
                            """
                        )
                        with st.popover(
                            str(day.day),
                            type="tertiary",
                            width="stretch",
                            key=popover_key,
                        ):
                            tooltip_lines = tooltip_text.splitlines()
                            st.markdown(f"**{tooltip_lines[0]}**")
                            if len(tooltip_lines) > 1:
                                st.markdown("  \n".join(tooltip_lines[1:]))
                            st.button(
                                "Restore automatic credit"
                                if day in manual_credit_exclusions
                                else "Remove manual credit"
                                if day in manual_credit_inclusions
                                else "Disable lesson credit"
                                if lesson_status in {"missed", "missed-second"}
                                else "Manually credit lesson",
                                key=action_key,
                                type="secondary",
                                on_click=toggle_manual_lesson_credit,
                                args=(
                                    day,
                                    event_category_for_date(
                                        day,
                                        public_holiday_dates,
                                    ),
                                    lesson_status in {"missed", "missed-second"},
                                ),
                                width="stretch",
                            )
                    else:
                        tooltip = html_escape(tooltip_text, quote=True).replace(
                            "\n",
                            "&#10;",
                        )
                        st.markdown(
                            f'<div class="calendar-day{day_classes}" '
                            f'data-tooltip="{tooltip}">{day_content}</div>',
                            unsafe_allow_html=True,
                        )

        if popover_style_rules:
            st.markdown(
                f"<style>{''.join(popover_style_rules)}</style>",
                unsafe_allow_html=True,
            )


if CREDIT_SETTINGS_DEFAULTS_KEY not in st.session_state:
    st.session_state[CREDIT_SETTINGS_DEFAULTS_KEY] = {
        "school": True,
        "centre": True,
        "public": True,
    }
for category, widget_key in CREDIT_SETTING_WIDGET_KEYS.items():
    if category not in st.session_state[CREDIT_SETTINGS_DEFAULTS_KEY]:
        st.session_state[CREDIT_SETTINGS_DEFAULTS_KEY][category] = True
    if widget_key not in st.session_state:
        st.session_state[widget_key] = (
            st.session_state[CREDIT_SETTINGS_DEFAULTS_KEY][category]
        )
if MANUAL_CREDIT_EXCLUSIONS_KEY not in st.session_state:
    st.session_state[MANUAL_CREDIT_EXCLUSIONS_KEY] = {}
if MANUAL_CREDIT_INCLUSIONS_KEY not in st.session_state:
    st.session_state[MANUAL_CREDIT_INCLUSIONS_KEY] = {}
if CUSTOM_CREDIT_KEY not in st.session_state:
    st.session_state[CUSTOM_CREDIT_KEY] = False
today_text = date.today().strftime("%d/%m/%Y")
st.session_state.setdefault(CANCELLATION_START_TEXT_KEY, today_text)
st.session_state.setdefault(CANCELLATION_END_TEXT_KEY, today_text)
st.session_state.setdefault(
    CANCELLATION_START_PICKER_KEY,
    parse_date_text(st.session_state[CANCELLATION_START_TEXT_KEY]),
)
st.session_state.setdefault(
    CANCELLATION_END_PICKER_KEY,
    parse_date_text(st.session_state[CANCELLATION_END_TEXT_KEY]),
)

input_column, calendar_column = st.columns([0.8, 1.2], gap="large")
calendar_slot = calendar_column.container()
breakdown_slot = calendar_column.container()

with input_column:
    with st.container(border=True, gap="xsmall"):
        st.subheader("Calculator Inputs")
        monthly_fee_label = (
            "Monthly Fee per Student ($)"
            if st.session_state.get("number_of_students", 1) > 1
            else "Monthly Fee ($)"
        )
        monthly_fee = st.number_input(
            monthly_fee_label,
            min_value=0.0,
            value=109.40,
            step=0.01,
            format="%.2f",
            key="monthly_fee",
        )
        number_of_students = st.number_input(
            "Number of Students",
            min_value=1,
            value=1,
            step=1,
            key="number_of_students",
        )
        multiple_students = number_of_students > 1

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

        start_date_column, start_picker_column = st.columns(
            [0.84, 0.16],
            gap="small",
            vertical_alignment="bottom",
        )
        with start_date_column:
            cancellation_start_text = st.text_input(
                "Cancellation Start Date",
                key=CANCELLATION_START_TEXT_KEY,
                placeholder="DD/MM/YYYY",
                on_change=update_calendar_date_from_text,
                args=(
                    CANCELLATION_START_TEXT_KEY,
                    CANCELLATION_START_PICKER_KEY,
                ),
            )
        with start_picker_column:
            with st.popover(
                "Pick",
                type="tertiary",
                icon=":material/calendar_month:",
                help="Choose the start date from a calendar.",
                width="stretch",
                key="cancellation_start_calendar_popover",
            ):
                st.date_input(
                    "Choose start date",
                    key=CANCELLATION_START_PICKER_KEY,
                    format="DD/MM/YYYY",
                    on_change=update_date_text_from_calendar,
                    args=(
                        CANCELLATION_START_TEXT_KEY,
                        CANCELLATION_START_PICKER_KEY,
                    ),
                )
        cancellation_start = parse_date_text(cancellation_start_text)

        end_date_column, end_picker_column = st.columns(
            [0.84, 0.16],
            gap="small",
            vertical_alignment="bottom",
        )
        with end_date_column:
            cancellation_end_text = st.text_input(
                "Cancellation End Date",
                key=CANCELLATION_END_TEXT_KEY,
                placeholder="DD/MM/YYYY",
                on_change=update_calendar_date_from_text,
                args=(
                    CANCELLATION_END_TEXT_KEY,
                    CANCELLATION_END_PICKER_KEY,
                ),
            )
        with end_picker_column:
            with st.popover(
                "Pick",
                type="tertiary",
                icon=":material/calendar_month:",
                help="Choose the end date from a calendar.",
                width="stretch",
                key="cancellation_end_calendar_popover",
            ):
                st.date_input(
                    "Choose end date",
                    key=CANCELLATION_END_PICKER_KEY,
                    format="DD/MM/YYYY",
                    on_change=update_date_text_from_calendar,
                    args=(
                        CANCELLATION_END_TEXT_KEY,
                        CANCELLATION_END_PICKER_KEY,
                    ),
                )
        cancellation_end = parse_date_text(cancellation_end_text)

        st.checkbox(
            "Credit School Holidays",
            key=CREDIT_SETTING_WIDGET_KEYS["school"],
            on_change=update_credit_setting_default,
            args=("school",),
        )

        st.checkbox(
            "Credit Centre Closed Days",
            key=CREDIT_SETTING_WIDGET_KEYS["centre"],
            on_change=update_credit_setting_default,
            args=("centre",),
        )

        st.checkbox(
            PUBLIC_HOLIDAY_CREDIT_LABEL,
            key=CREDIT_SETTING_WIDGET_KEYS["public"],
            on_change=update_credit_setting_default,
            args=("public",),
        )

        st.checkbox(
            "Custom",
            key=CUSTOM_CREDIT_KEY,
            on_change=clear_custom_credit_overrides,
        )

        afl_public_holiday_date = st.date_input(
            "Friday before AFL Grand Final (2027, optional)",
            value=None,
            min_value=date(2027, 1, 1),
            max_value=date(2027, 12, 31),
            format="DD/MM/YYYY",
            help="Choose the 2027 Friday before the AFL Grand Final.",
        )

        calculate_clicked = st.button(
            "Calculate Credit",
            type="primary",
            use_container_width=True,
            key="calculate_credit_button",
        )
    summary_slot = st.container()

credit_settings = st.session_state[CREDIT_SETTINGS_DEFAULTS_KEY]
credit_school_holiday = bool(credit_settings["school"])
credit_centre_closed = bool(credit_settings["centre"])
credit_public_holiday = bool(credit_settings["public"])
manual_credit_exclusions = dict(
    st.session_state[MANUAL_CREDIT_EXCLUSIONS_KEY]
)
manual_credit_inclusions = dict(
    st.session_state[MANUAL_CREDIT_INCLUSIONS_KEY]
)
manual_excluded_dates = frozenset(manual_credit_exclusions)
manual_included_dates = frozenset(manual_credit_inclusions)
custom_credit_changed = bool(
    st.session_state.pop(CUSTOM_CREDIT_CHANGED_KEY, False)
)

afl_public_holiday_date_valid = (
    afl_public_holiday_date is None
    or afl_public_holiday_date.weekday() == calendar.FRIDAY
)
public_holiday_names = dict(PUBLIC_HOLIDAY_NAMES_2027)
if afl_public_holiday_date is not None and afl_public_holiday_date_valid:
    public_holiday_names[afl_public_holiday_date] = (
        "Friday before AFL Grand Final"
    )
public_holiday_dates = frozenset(public_holiday_names)

date_range_valid = (
    cancellation_start is not None
    and cancellation_end is not None
    and cancellation_end >= cancellation_start
)
current_inputs = (
    monthly_fee,
    number_of_students,
    swim_day,
    second_swim_day,
    cancellation_start,
    cancellation_end,
    credit_school_holiday,
    credit_centre_closed,
    credit_public_holiday,
    afl_public_holiday_date,
    tuple(sorted(manual_credit_exclusions.items())),
    tuple(sorted(manual_credit_inclusions.items())),
)

if (
    (calculate_clicked or custom_credit_changed)
    and date_range_valid
    and afl_public_holiday_date_valid
):
    calculated_monthly_results, calculated_total_credit = calculate_monthly_credits(
        monthly_fee * number_of_students,
        swim_day,
        second_swim_day,
        cancellation_start,
        cancellation_end,
        credit_school_holiday,
        credit_centre_closed,
        credit_public_holiday,
        public_holiday_dates,
        manual_excluded_dates,
        manual_included_dates,
    )
    st.session_state["calculation_result"] = {
        "inputs": current_inputs,
        "monthly_results": calculated_monthly_results,
        "total_credit": calculated_total_credit,
    }

saved_calculation = st.session_state.get("calculation_result")
has_calculated = (
    date_range_valid
    and afl_public_holiday_date_valid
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
if number_of_students == 2:
    total_credit_help = "Total credit shown is for both students."
elif multiple_students:
    total_credit_help = (
        f"Total credit shown is for all {number_of_students} students."
    )
else:
    total_credit_help = "Total credit shown is for this student."

with summary_slot:
    with st.container(border=True):
        st.subheader("Credit Summary")

        if cancellation_start is None:
            st.error(
                "Enter a valid Cancellation Start Date in DD/MM/YYYY format."
            )
        if cancellation_end is None:
            st.error(
                "Enter a valid Cancellation End Date in DD/MM/YYYY format."
            )
        if (
            cancellation_start is not None
            and cancellation_end is not None
            and cancellation_end < cancellation_start
        ):
            st.error(
                "The Cancellation End Date cannot be before the Cancellation Start Date."
            )
        if not afl_public_holiday_date_valid:
            st.error(
                "The Friday before the AFL Grand Final must be a Friday in 2027."
            )

        if has_calculated and date_range_valid:
            first_metric, second_metric = st.columns(2)
            first_metric.metric(
                "Total Credit",
                f"${total_credit:.2f}",
                help=total_credit_help,
            )
            second_metric.metric(
                "Missed Lessons Credited",
                (
                    f"{total_missed_lessons} per student"
                    if multiple_students
                    else total_missed_lessons
                ),
            )
        else:
            first_metric, second_metric = st.columns(2)
            first_metric.metric(
                "Total Credit",
                "—",
                help=total_credit_help,
            )
            second_metric.metric(
                "Missed Lessons Credited",
                "— per student" if multiple_students else "—",
            )

        st.caption(
            "Swim Days: "
            f"{swim_day}"
            f"{f' and {second_swim_day}' if second_swim_day else ''}"
        )
        if multiple_students:
            st.caption(
                f"Students: {number_of_students} "
                f"(monthly fee per student: ${monthly_fee:.2f})"
            )
        else:
            st.caption(f"Student: 1 (monthly fee: ${monthly_fee:.2f})")
        st.caption(
            "Credit School Holidays: "
            f"{'Yes' if credit_school_holiday else 'No'}"
        )
        st.caption(
            "Credit Centre Closed Days: "
            f"{'Yes' if credit_centre_closed else 'No'}"
        )
        st.caption(
            f"{PUBLIC_HOLIDAY_CREDIT_LABEL}: "
            f"{'Yes' if credit_public_holiday else 'No'}"
        )
        st.caption(
            "Friday before AFL Grand Final: "
            f"{afl_public_holiday_date or 'Not set'}"
        )

with breakdown_slot:
    breakdown_title_column, pdf_download_column = st.columns(
        [0.74, 0.26],
        gap="small",
        vertical_alignment="center",
    )
    with breakdown_title_column:
        st.subheader("Detailed Monthly Breakdown")

    if has_calculated and date_range_valid:
        missed_lessons_header = (
            "Missed Lessons Credited per Student"
            if multiple_students
            else "Missed Lessons Credited"
        )
        lesson_value_header = (
            "Lesson Value per Student" if multiple_students else "Lesson Value"
        )
        monthly_credit_header = (
            "Monthly Credit per Student"
            if multiple_students
            else "Monthly Credit"
        )
        displayed_results = [
            {
                "Month": result["Month"],
                "Qualifying Lessons": result["Qualifying Lessons"],
                "Public Holiday Lessons Credited": result["Public Holiday Lessons"],
                missed_lessons_header: result["Missed Lessons"],
                lesson_value_header: (
                    f"${result['Lesson Value'] / number_of_students:.2f}"
                ),
                monthly_credit_header: (
                    f"${result['Monthly Credit'] / number_of_students:.2f}"
                ),
            }
            for result in monthly_results
        ]
        pdf_results = [
            {
                "Month": result["Month"],
                "Qualifying Lessons": result["Qualifying Lessons"],
                "Public Holiday Lessons Credited": result["Public Holiday Lessons"],
                missed_lessons_header: result["Missed Lessons"],
                lesson_value_header: (
                    f"${result['Lesson Value'] / number_of_students:.2f}"
                ),
                monthly_credit_header: (
                    f"${result['Monthly Credit'] / number_of_students:.2f}"
                ),
            }
            for result in monthly_results
        ]
        pdf_total = sum(
            Decimal(row[monthly_credit_header].replace("$", ""))
            for row in pdf_results
        )
        grand_total = pdf_total * number_of_students
        swim_days_text = (
            f"{swim_day}"
            f"{f' and {second_swim_day}' if second_swim_day else ''}"
        )
        fee_summary = (
            f"Monthly fee per student: ${monthly_fee:.2f} | "
            f"Students: {number_of_students}"
            if multiple_students
            else f"Monthly fee: ${monthly_fee:.2f} | Student: 1"
        )
        report_summary_lines = [
            f"Cancellation period: {cancellation_start} to {cancellation_end}",
            f"{fee_summary} | Swim days: {swim_days_text}",
            f"Credit School Holidays: {'Yes' if credit_school_holiday else 'No'}",
            f"Credit Centre Closed Days: {'Yes' if credit_centre_closed else 'No'}",
            (
                f"{PUBLIC_HOLIDAY_CREDIT_LABEL}: "
                f"{'Yes' if credit_public_holiday else 'No'}"
            ),
        ]
        if afl_public_holiday_date is not None:
            report_summary_lines.append(
                f"Friday before AFL Grand Final: {afl_public_holiday_date}"
            )
        if multiple_students:
            report_summary_lines.append(
                "Monthly credit amounts and lesson counts below are per student."
            )
            grand_total_lines = (
                f"Total per student: ${pdf_total:.2f}",
                (
                    f"Grand total: ${pdf_total:.2f} x "
                    f"{number_of_students} students = ${grand_total:.2f}"
                ),
            )
        else:
            grand_total_lines = (f"Grand total: ${grand_total:.2f}",)
        pdf_data = create_monthly_breakdown_pdf(
            pdf_results,
            report_summary_lines,
            grand_total_lines,
        )
        with pdf_download_column:
            st.download_button(
                "Download PDF",
                data=pdf_data,
                file_name="swimming_credit_monthly_breakdown.pdf",
                mime="application/pdf",
                icon=":material/download:",
                help="Download the monthly breakdown as a PDF.",
                on_click="ignore",
                width="stretch",
            )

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
                elif column_name == missed_lessons_header:
                    selected_calendar_dates = set(
                        selected_result["Missed Lesson Dates"]
                    )
                elif column_name == "Public Holiday Lessons Credited":
                    selected_calendar_dates = set(
                        selected_result["Public Holiday Lesson Dates"]
                    )
    else:
        st.caption("Click Calculate Credit to display the monthly breakdown.")

with calendar_slot:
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
            background: #d64545;
            color: white;
        }
        .key-school-holiday {
            color: #6b9fce;
        }
        .key-public-holiday {
            background: #d95791;
            color: white;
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
            outline: 2px solid #d99032;
            outline-offset: 1px;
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
                <span>School Holidays</span>
            </div>
            <div class="calendar-key-item">
                <span class="calendar-key-sample key-public-holiday">1</span>
                <span>Public Holiday - Centre Closed</span>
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
                <span>Missed Lessons Not Credited</span>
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

        month_container = (
            st.container(
                height=500,
                border=False,
                key="calendar_month_scroll",
            )
            if len(months) > 2
            else st.container()
        )
        with month_container:
            for row_start in range(0, len(months), 2):
                row_months = months[row_start:row_start + 2]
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
                            credit_public_holiday,
                            public_holiday_dates,
                            public_holiday_names,
                            selected_calendar_dates,
                            manual_credit_exclusions,
                            manual_credit_inclusions,
                        )
