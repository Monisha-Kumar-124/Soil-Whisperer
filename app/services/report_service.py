"""CSV and PDF report generation service for Soil Whisperer."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models import (
    CropRecommendationRecord,
    FarmerCrop,
    FertilizerRecord,
    HarvestRecord,
    IrrigationHistory,
    IrrigationPrediction,
    SoilAnalysis,
    User,
    UserProfile,
)

FOREST_GREEN = colors.HexColor("#1B4332")
LEAF_GREEN = colors.HexColor("#2D6A4F")
SAGE_LIGHT = colors.HexColor("#E9F5EC")
WARM_BEIGE = colors.HexColor("#F3EFE6")
TEXT_DARK = colors.HexColor("#1F2933")


def generate_csv_report(user_id: int, report_type: str = "all") -> tuple[str, str]:
    """Return (filename, csv_content_string) for the requested user-scoped report."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    rtype = report_type.lower().strip()

    if rtype == "crops":
        writer.writerow(["Crop Name", "Variety", "Field", "Area (acres)", "Sowing Date", "Expected Harvest", "Status", "Notes"])
        for c in FarmerCrop.query.filter_by(user_id=user_id).order_by(FarmerCrop.created_at.desc()).all():
            writer.writerow([c.crop_name, c.variety, c.field_name, c.area_acres or "", c.sowing_date or "", c.expected_harvest_date or "", c.status, c.notes])
        return f"soil_whisperer_crops_{stamp}.csv", buf.getvalue()

    if rtype == "soil":
        writer.writerow(["Date (UTC)", "Data Source", "Soil Type", "N", "P", "K", "pH", "Moisture (%)", "Temp (°C)", "Organic Carbon (%)", "Health Score", "Status"])
        for s in SoilAnalysis.query.filter_by(user_id=user_id).order_by(SoilAnalysis.created_at.desc()).all():
            writer.writerow([
                s.created_at.strftime("%Y-%m-%d %H:%M"), s.data_source_label, s.soil_type,
                s.nitrogen, s.phosphorus, s.potassium, s.ph, s.moisture, s.temperature,
                s.organic_carbon if s.organic_carbon is not None else "", s.health_score, s.health_status,
            ])
        return f"soil_whisperer_soil_{stamp}.csv", buf.getvalue()

    if rtype == "irrigation":
        writer.writerow(["Date (UTC)", "Crop", "Soil Moisture (%)", "Target (%)", "Temp (°C)", "Rainfall (mm)", "ETo (mm/day)", "Watering Required", "Confidence", "Rec. Water (mm)", "Suggested Window"])
        for p in IrrigationPrediction.query.filter_by(user_id=user_id).order_by(IrrigationPrediction.created_at.desc()).all():
            writer.writerow([
                p.created_at.strftime("%Y-%m-%d %H:%M"), p.crop_name, p.soil_moisture, p.expected_moisture,
                p.temperature, p.rainfall, p.eto_mm_day, "Yes" if p.watering_required else "No",
                p.confidence if p.confidence is not None else "", p.recommended_water_mm, p.suggested_time,
            ])
        return f"soil_whisperer_irrigation_{stamp}.csv", buf.getvalue()

    if rtype == "fertilizer":
        writer.writerow(["Date (UTC)", "Crop", "Growth Stage", "N", "P", "K", "pH", "Lab Test Confirmed", "Recommended Category", "Reason"])
        for f in FertilizerRecord.query.filter_by(user_id=user_id).order_by(FertilizerRecord.created_at.desc()).all():
            writer.writerow([
                f.created_at.strftime("%Y-%m-%d %H:%M"), f.crop_name, f.growth_stage,
                f.nitrogen, f.phosphorus, f.potassium, f.ph, "Yes" if f.has_lab_test else "No",
                f.recommended_category, f.reason,
            ])
        return f"soil_whisperer_fertilizer_{stamp}.csv", buf.getvalue()

    if rtype == "harvest":
        writer.writerow(["Crop", "Variety", "Location", "Sowing Date", "Expected Harvest Date", "Min Days", "Max Days", "Current Stage", "Days Remaining", "Conditions"])
        for h in HarvestRecord.query.filter_by(user_id=user_id).order_by(HarvestRecord.created_at.desc()).all():
            writer.writerow([
                h.crop_name, h.variety, h.location, h.sowing_date, h.expected_harvest_date,
                h.estimated_min_days, h.estimated_max_days, h.current_stage, h.days_remaining, h.growing_conditions,
            ])
        return f"soil_whisperer_harvest_{stamp}.csv", buf.getvalue()

    # Combined "all" summary export
    writer.writerow(["Section", "Date", "Crop / Subject", "Key Metric", "Summary / Status"])
    for c in FarmerCrop.query.filter_by(user_id=user_id).order_by(FarmerCrop.created_at.desc()).all():
        writer.writerow(["Farmer Crop", str(c.sowing_date or c.created_at.date()), c.crop_name, f"{c.area_acres or 0} acres", c.status])
    for s in SoilAnalysis.query.filter_by(user_id=user_id).order_by(SoilAnalysis.created_at.desc()).all():
        writer.writerow(["Soil Analysis", s.created_at.strftime("%Y-%m-%d"), s.soil_type, f"Score {s.health_score}/100", f"{s.health_status} ({s.data_source_label})"])
    for p in IrrigationPrediction.query.filter_by(user_id=user_id).order_by(IrrigationPrediction.created_at.desc()).all():
        writer.writerow(["Irrigation Prediction", p.created_at.strftime("%Y-%m-%d"), p.crop_name, f"ETo {p.eto_mm_day} mm/d", f"Water: {'Yes' if p.watering_required else 'No'} ({p.recommended_water_mm} mm)"])
    for h in IrrigationHistory.query.filter_by(user_id=user_id).order_by(IrrigationHistory.irrigated_at.desc()).all():
        writer.writerow(["Irrigation Action", h.irrigated_at.strftime("%Y-%m-%d"), h.crop_name, f"{h.water_applied_mm or 0} mm", h.action_taken])
    for f in FertilizerRecord.query.filter_by(user_id=user_id).order_by(FertilizerRecord.created_at.desc()).all():
        writer.writerow(["Fertilizer Guide", f.created_at.strftime("%Y-%m-%d"), f.crop_name, f.growth_stage, f.recommended_category])
    for rec in HarvestRecord.query.filter_by(user_id=user_id).order_by(HarvestRecord.created_at.desc()).all():
        writer.writerow(["Harvest Plan", str(rec.expected_harvest_date), rec.crop_name, rec.current_stage, f"{rec.days_remaining} days remaining"])
    for cr in CropRecommendationRecord.query.filter_by(user_id=user_id).order_by(CropRecommendationRecord.created_at.desc()).all():
        writer.writerow(["Crop ML Rec.", cr.created_at.strftime("%Y-%m-%d"), cr.top_crop, f"p={cr.top_confidence or 0:.2f}", cr.soil_type])
    return f"soil_whisperer_full_report_{stamp}.csv", buf.getvalue()


def _styled_table(data: list[list[str]], col_widths: list[float]) -> Table:
    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), FOREST_GREEN),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8.5),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
            ("TOPPADDING", (0, 0), (-1, 0), 6),
            ("BACKGROUND", (0, 1), (-1, -1), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SAGE_LIGHT]),
            ("TEXTCOLOR", (0, 1), (-1, -1), TEXT_DARK),
            ("FONTSIZE", (0, 1), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CFD8D3")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    return table


def generate_pdf_report(user: User, profile: UserProfile | None) -> tuple[str, bytes]:
    """Generate a styled PDF farming report containing the user's actual DB records."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title="Soil Whisperer Farming Report",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("SWTitle", parent=styles["Heading1"], textColor=FOREST_GREEN, fontSize=18, spaceAfter=4)
    subtitle_style = ParagraphStyle("SWSub", parent=styles["Normal"], textColor=LEAF_GREEN, fontSize=9.5, spaceAfter=12)
    h2_style = ParagraphStyle("SWH2", parent=styles["Heading2"], textColor=FOREST_GREEN, fontSize=12, spaceBefore=12, spaceAfter=6)
    body_style = ParagraphStyle("SWBody", parent=styles["Normal"], textColor=TEXT_DARK, fontSize=8.5, leading=11)

    farmer_name = profile.full_name if profile else user.email
    location = profile.display_location if profile else "Not specified"
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    story = [
        Paragraph("SOIL WHISPERER — Smart Farming Report", title_style),
        Paragraph("Listen to Your Soil. Grow a Better Future.", subtitle_style),
    ]

    summary_table = Table(
        [
            ["Farmer", farmer_name, "Generated", generated_at],
            ["Email", user.email, "Location", location],
            ["Primary Soil", profile.primary_soil_type if profile else "Loamy", "Farm Size", f"{profile.farm_size_acres} acres" if profile and profile.farm_size_acres else "Not set"],
        ],
        colWidths=[2.8 * cm, 6.2 * cm, 2.8 * cm, 6.2 * cm],
    )
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), WARM_BEIGE),
        ("BACKGROUND", (2, 0), (2, -1), WARM_BEIGE),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CFC7B8")),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(summary_table)

    # 1. Farmer Crops
    story.append(Paragraph("1. Registered Crops", h2_style))
    crops = FarmerCrop.query.filter_by(user_id=user.id).order_by(FarmerCrop.created_at.desc()).limit(15).all()
    if crops:
        rows = [["Crop", "Field", "Area (ac)", "Sowing", "Est. Harvest", "Status"]]
        for c in crops:
            rows.append([c.crop_name, c.field_name, str(c.area_acres or "—"), str(c.sowing_date or "—"), str(c.expected_harvest_date or "—"), c.status.title()])
        story.append(_styled_table(rows, [3.2 * cm, 3.6 * cm, 2.0 * cm, 3.0 * cm, 3.2 * cm, 3.0 * cm]))
    else:
        story.append(Paragraph("No crops registered yet.", body_style))

    # 2. Soil Health Analyses
    story.append(Paragraph("2. Recent Soil Health Analyses", h2_style))
    soils = SoilAnalysis.query.filter_by(user_id=user.id).order_by(SoilAnalysis.created_at.desc()).limit(10).all()
    if soils:
        rows = [["Date", "Source", "N/P/K", "pH", "Moist %", "Score / Status"]]
        for s in soils:
            rows.append([
                s.created_at.strftime("%Y-%m-%d"),
                s.data_source_label,
                f"{s.nitrogen:g}/{s.phosphorus:g}/{s.potassium:g}",
                f"{s.ph:.1f}",
                f"{s.moisture:.0f}%",
                f"{s.health_score}/100 ({s.health_status})",
            ])
        story.append(_styled_table(rows, [2.4 * cm, 3.6 * cm, 2.8 * cm, 1.5 * cm, 2.0 * cm, 5.7 * cm]))
    else:
        story.append(Paragraph("No soil analyses recorded yet.", body_style))

    # 3. Smart Irrigation Predictions
    story.append(Paragraph("3. Recent Smart Irrigation Predictions", h2_style))
    preds = IrrigationPrediction.query.filter_by(user_id=user.id).order_by(IrrigationPrediction.created_at.desc()).limit(10).all()
    if preds:
        rows = [["Date", "Crop", "Moist/Target", "ETo", "Decision", "Est. Depth"]]
        for p in preds:
            rows.append([
                p.created_at.strftime("%Y-%m-%d"),
                p.crop_name,
                f"{p.soil_moisture:.0f}% / {p.expected_moisture:.0f}%",
                f"{p.eto_mm_day:.2f} mm/d",
                "Irrigate" if p.watering_required else "Hold",
                f"{p.recommended_water_mm:.1f} mm" if p.watering_required else "0 mm",
            ])
        story.append(_styled_table(rows, [2.6 * cm, 3.2 * cm, 3.2 * cm, 2.8 * cm, 3.0 * cm, 3.2 * cm]))
    else:
        story.append(Paragraph("No irrigation predictions recorded yet.", body_style))

    # 4. Fertilizer & Harvest Summary
    story.append(Paragraph("4. Recent Fertilizer Guidance", h2_style))
    ferts = FertilizerRecord.query.filter_by(user_id=user.id).order_by(FertilizerRecord.created_at.desc()).limit(8).all()
    if ferts:
        rows = [["Date", "Crop", "Stage", "Lab Verified", "Category"]]
        for f in ferts:
            rows.append([
                f.created_at.strftime("%Y-%m-%d"),
                f.crop_name,
                f.growth_stage,
                "Yes" if f.has_lab_test else "No",
                f.recommended_category[:65],
            ])
        story.append(_styled_table(rows, [2.4 * cm, 2.6 * cm, 2.6 * cm, 2.2 * cm, 8.2 * cm]))
    else:
        story.append(Paragraph("No fertilizer records yet.", body_style))

    story.append(Paragraph("5. Harvest Predictions", h2_style))
    harvests = HarvestRecord.query.filter_by(user_id=user.id).order_by(HarvestRecord.created_at.desc()).limit(8).all()
    if harvests:
        rows = [["Crop", "Sown", "Est. Harvest", "Stage", "Remaining"]]
        for h in harvests:
            rows.append([h.crop_name, str(h.sowing_date), str(h.expected_harvest_date), h.current_stage, f"{h.days_remaining} d"])
        story.append(_styled_table(rows, [3.6 * cm, 3.2 * cm, 3.4 * cm, 4.6 * cm, 3.2 * cm]))
    else:
        story.append(Paragraph("No harvest predictions recorded yet.", body_style))

    story.append(Spacer(1, 12))
    story.append(Paragraph(
        "<i>Note: Harvest dates, evapotranspiration estimates, and ML predictions are decision-support estimates "
        "derived from entered conditions and reference models. Always confirm fertilizer dosages and major field "
        "actions with certified local soil testing laboratories and agricultural extension services.</i>",
        body_style,
    ))

    doc.build(story)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"soil_whisperer_report_{stamp}.pdf", buf.getvalue()
