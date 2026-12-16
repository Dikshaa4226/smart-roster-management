import csv
import io
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Font, Alignment


STATUS_FILLS = {
    "Working": "DCFCE7",     # light green
    "Weekly Off": "F1F5F9",  # light slate
    "Leave": "FEE2E2",       # light red
    "Comp-Off": "FFEDD5",    # light orange
    "Holiday": "DBEAFE",     # light blue
    "Unassigned": "FEF9C3",  # light yellow
}


def build_roster_matrix(db, roster_id):
    """Build normalized rows for CSV/Excel export."""
    roster = db.rosters.find_one({"_id": roster_id}) if not isinstance(roster_id, str) else None
    from utils.serializers import to_object_id
    if roster is None:
        roster = db.rosters.find_one({"_id": to_object_id(roster_id)})
    if not roster:
        raise ValueError("Roster not found")

    employees = sorted(list(db.employees.find({})), key=lambda e: e.get("employee_id", ""))
    pods_map = {str(p["_id"]): p["name"] for p in db.pods.find({})}
    brands_map = {str(b["_id"]): b["name"] for b in db.brands.find({})}
    procs_map = {str(p["_id"]): p["code"] for p in db.processes.find({})}

    entries = list(db.roster_entries.find({"roster_id": str(roster["_id"])}))
    entry_map = {(str(e["employee_id"]), e["date"]): e for e in entries}
    dates = sorted({e["date"] for e in entries})

    rows = []
    for emp in employees:
        emp_id = str(emp["_id"])
        pod_name = pods_map.get(str(emp.get("pod_id", "")), "-")
        emp_brands = ", ".join(brands_map.get(str(b), "") for b in emp.get("assigned_brands", []) if str(b) in brands_map) or "Backup Pool"
        row = {
            "Employee ID": emp.get("employee_id", ""),
            "Full Name": emp.get("full_name", ""),
            "Pod": pod_name,
            "Assigned Brands": emp_brands,
        }
        for dt in dates:
            entry = entry_map.get((emp_id, dt))
            if not entry:
                row[dt] = "-"
            else:
                st = entry.get("status", "")
                if st == "Working":
                    assigns = entry.get("assignments", [])
                    if assigns:
                        labels = []
                        for a in assigns:
                            b_name = brands_map.get(str(a.get("brand_id")), "")
                            p_code = procs_map.get(str(a.get("process_id")), "")
                            prefix = "[B] " if a.get("is_backup") else ""
                            labels.append(f"{prefix}{b_name}:{p_code}")
                        row[dt] = "Working (" + ", ".join(labels) + ")"
                    else:
                        row[dt] = "Working (Pool)"
                else:
                    row[dt] = st
        rows.append(row)

    return roster, dates, rows, entry_map, employees


def export_roster_csv(db, roster_id):
    roster, dates, rows, _, _ = build_roster_matrix(db, roster_id)
    output = io.StringIO()
    fieldnames = ["Employee ID", "Full Name", "Pod", "Assigned Brands"] + dates
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return output.getvalue(), f"roster_{roster['year']}_{roster['month']:02d}.csv"


def export_roster_excel(db, roster_id):
    roster, dates, rows, entry_map, employees = build_roster_matrix(db, roster_id)
    wb = Workbook()
    ws = wb.active
    ws.title = f"Roster {roster['year']}-{roster['month']:02d}"

    headers = ["Employee ID", "Full Name", "Pod", "Assigned Brands"] + dates
    ws.append(headers)
    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row_idx, (emp, row_dict) in enumerate(zip(employees, rows), start=2):
        emp_id = str(emp["_id"])
        values = [row_dict.get(h, "") for h in headers]
        ws.append(values)
        for col_idx, h in enumerate(headers, start=1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = Font(size=9)
            if col_idx > 4:
                entry = entry_map.get((emp_id, h))
                st = entry.get("status", "Unassigned") if entry else "Unassigned"
                fill_hex = STATUS_FILLS.get(st, "FFFFFF")
                cell.fill = PatternFill(start_color=fill_hex, end_color=fill_hex, fill_type="solid")
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws.column_dimensions["A"].width = 13
    ws.column_dimensions["B"].width = 22
    ws.column_dimensions["C"].width = 18
    ws.column_dimensions["D"].width = 28
    for col_idx in range(5, len(headers) + 1):
        col_letter = ws.cell(row=1, column=col_idx).column_letter
        ws.column_dimensions[col_letter].width = 18

    ws.freeze_panes = "E2"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue(), f"roster_{roster['year']}_{roster['month']:02d}.xlsx"
