import docx
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

doc = docx.Document()
tbl = doc.add_table(rows=2, cols=2)
tblBorders = parse_xml(
    f'<w:tblBorders {nsdecls("w")}>'
    f'<w:top w:val="single" w:sz="6" w:space="0" w:color="000000"/>'
    f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="000000"/>'
    f'<w:insideH w:val="none"/>'
    f'<w:left w:val="none"/>'
    f'<w:right w:val="none"/>'
    f'<w:insideV w:val="none"/>'
    f'</w:tblBorders>'
)
tbl._tbl.tblPr.append(tblBorders)
doc.save('test_tbl.docx')
print('Table created successfully with custom borders')
