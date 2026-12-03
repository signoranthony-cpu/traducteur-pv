"""Génère des PV fictifs (FR et NL) pour tester la mise en page. Contenu entièrement inventé."""
import sys
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_JUSTIFY, TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

pdfmetrics.registerFont(TTFont("Liberation", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"))
pdfmetrics.registerFont(TTFont("Liberation-Bold", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"))

base = ParagraphStyle("b", fontName="Liberation", fontSize=10, leading=13, alignment=TA_JUSTIFY, spaceAfter=6)
title = ParagraphStyle("t", fontName="Liberation-Bold", fontSize=13, leading=16, alignment=TA_CENTER, spaceAfter=4)
small = ParagraphStyle("s", fontName="Liberation", fontSize=8, leading=10)
bold = ParagraphStyle("bb", parent=base, fontName="Liberation-Bold")

FR = dict(
    head=["POLICE LOCALE – ZONE FICTIVE", "Service d'enquêtes et de recherche", "Rue de l'Exemple 1, 6000 Charleroi"],
    pj="PRO JUSTITIA", title="PROCÈS-VERBAL D'AUDITION", ref="PV n° CH.99.L1.012345/2026 – Notice parquet : CH99.XX.123456/26",
    ident=[("Nom :", "DUPONT"), ("Prénom :", "Jean"), ("Né le :", "12/03/1985 à Namur"), ("Qualité :", "Témoin"),
           ("Adresse :", "Avenue Imaginaire 25, 6000 Charleroi")],
    paras=[
        "L'an deux mille vingt-six, le 14 novembre, à 10 heures 15, nous soussigné, inspecteur principal de police, procédons à l'audition de la personne mentionnée ci-dessus, à la demande du procureur du Roi de Charleroi.",
        "Préalablement à l'audition, nous informons la personne entendue de ses droits conformément à l'article 47bis du Code d'instruction criminelle : elle peut demander que toutes les questions qui lui sont posées et les réponses qu'elle donne soient actées dans les termes utilisés ; elle ne peut être contrainte de s'accuser elle-même.",
        "<b>Déclaration :</b> Le 12 novembre 2026 vers 22 heures, je rentrais à mon domicile lorsque j'ai vu deux individus près du véhicule de mon voisin. L'un d'eux portait une veste sombre. Je n'ai pas vu leur visage. Ils sont partis en direction de la gare à bord d'une voiture grise immatriculée 1-ABC-123.",
        "Je n'ai jamais vu ces personnes auparavant. Je suis disposé à être entendu à nouveau si nécessaire. Je n'ai rien d'autre à déclarer.",
        "Lecture faite, la personne entendue persiste dans ses déclarations et signe avec nous. Clôturé le 14 novembre 2026 à 11 heures 02.",
    ],
    sig=["La personne entendue,", "L'inspecteur principal,"],
)
NL = dict(
    head=["LOKALE POLITIE – FICTIEVE ZONE", "Lokale recherchedienst", "Voorbeeldstraat 1, 9000 Gent"],
    pj="PRO JUSTITIA", title="PROCES-VERBAAL VAN VERHOOR", ref="PV nr. GE.99.L2.054321/2026 – Notitie parket: GE99.YY.654321/26",
    ident=[("Naam:", "JANSSENS"), ("Voornaam:", "Pieter"), ("Geboren op:", "05/07/1990 te Brugge"), ("Hoedanigheid:", "Getuige"),
           ("Adres:", "Denkbeeldige Laan 12, 9000 Gent")],
    paras=[
        "In het jaar tweeduizend zesentwintig, op 14 november, om 10.15 uur, gaan wij, ondergetekende hoofdinspecteur van politie, over tot het verhoor van de hierboven vermelde persoon, op vraag van de procureur des Konings te Gent.",
        "Voorafgaand aan het verhoor wordt de ondervraagde persoon in kennis gesteld van zijn rechten overeenkomstig artikel 47bis van het Wetboek van strafvordering: hij kan vragen dat alle vragen die hem worden gesteld en de antwoorden die hij geeft, worden genoteerd in de gebruikte bewoordingen; hij kan niet worden verplicht zichzelf te beschuldigen.",
        "<b>Verklaring:</b> Op 12 november 2026 rond 22 uur kwam ik thuis toen ik twee personen zag bij het voertuig van mijn buurman. Een van hen droeg een donkere jas. Ik heb hun gezicht niet gezien. Zij zijn vertrokken in de richting van het station met een grijze wagen met nummerplaat 1-ABC-123.",
        "Ik heb deze personen nooit eerder gezien. Ik ben bereid om opnieuw verhoord te worden indien nodig. Ik heb niets meer te verklaren.",
        "Na voorlezing volhardt de ondervraagde persoon in zijn verklaringen en ondertekent hij met ons. Afgesloten op 14 november 2026 om 11.02 uur.",
    ],
    sig=["De ondervraagde persoon,", "De hoofdinspecteur,"],
)


def build(path, D):
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=55, rightMargin=55, topMargin=45, bottomMargin=45)
    st = []
    head = Table([[Paragraph("<br/>".join(D["head"]), small), Paragraph(f"<b>{D['pj']}</b>", ParagraphStyle('pj', parent=small, fontSize=11, alignment=2))]],
                 colWidths=[300, 185])
    head.setStyle(TableStyle([("BOX", (0, 0), (0, 0), 0.6, colors.black), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    st += [head, Spacer(1, 14), Paragraph(D["title"], title), Paragraph(D["ref"], ParagraphStyle('r', parent=small, alignment=TA_CENTER)), Spacer(1, 12)]
    t = Table([[Paragraph(f"<b>{a}</b>", base), Paragraph(b, base)] for a, b in D["ident"]], colWidths=[110, 375])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#e8eef6")),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    st += [t, Spacer(1, 12)]
    for p in D["paras"]:
        st.append(Paragraph(p, base))
    st.append(Spacer(1, 30))
    sig = Table([[Paragraph(D["sig"][0], base), Paragraph(D["sig"][1], base)]], colWidths=[240, 245])
    st.append(sig)
    st.append(PageBreak())
    for p in D["paras"][1:3]:
        st.append(Paragraph(p, base))
    doc.build(st)


if __name__ == "__main__":
    import os
    os.makedirs(sys.argv[1], exist_ok=True)
    build(sys.argv[1] + "/PV_test_FR.pdf", FR)
    build(sys.argv[1] + "/PV_test_NL.pdf", NL)
    print("ok")


def build_docx(path):
    from docx import Document
    d = Document()
    d.sections[0].header.paragraphs[0].text = "Lokale Politie Fictieve Zone – PV nr. XX.99.L1.000001/2026"
    d.add_heading("PROCES-VERBAAL VAN VERHOOR", 1)
    p = d.add_paragraph()
    r = p.add_run("Verklaring: ")
    r.bold = True
    p.add_run("Op woensdag 05/01/2022 rond 22 uur zag ik twee personen in de Voorbeeldstraat. "
              "Ik heb hun gezicht niet gezien.")
    t = d.add_table(rows=2, cols=2)
    for i, (a, b) in enumerate([("Verdachte", "Onbekend(e)"), ("Gemeente", "9000 Gent")]):
        t.cell(i, 0).text, t.cell(i, 1).text = a, b
    d.save(path)


if __name__ == "__main__" and len(sys.argv) > 1:
    build_docx(sys.argv[1] + "/PV_test_NL.docx")
