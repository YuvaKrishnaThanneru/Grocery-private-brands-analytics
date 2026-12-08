Attribute VB_Name = "RefreshWBR"
' Refreshes the weekly business review workbook after new CSVs land in data/out.
' Usage: open private_brands_wbr.xlsx, import this module, run RefreshWBR.
Option Explicit

Public Sub RefreshWBR()
    Dim ws As Worksheet, lastRow As Long, lastCol As Long
    Application.ScreenUpdating = False
    ThisWorkbook.RefreshAll
    Set ws = ThisWorkbook.Worksheets("WBR")
    lastRow = ws.Cells(ws.Rows.Count, 1).End(xlUp).Row
    lastCol = ws.Cells(1, ws.Columns.Count).End(xlToLeft).Column
    ' Sort categories by private-brand sales, largest first
    ws.Range(ws.Cells(1, 1), ws.Cells(lastRow, lastCol)).Sort _
        Key1:=ws.Cells(1, 3), Order1:=xlDescending, Header:=xlYes
    ws.Columns.AutoFit
    Application.ScreenUpdating = True
End Sub

Public Sub ExportWBRtoPDF()
    Dim path As String
    path = ThisWorkbook.Path & "\WBR_" & Format(Date, "yyyy-mm-dd") & ".pdf"
    ThisWorkbook.Worksheets(Array("WBR", "Pain points")).Select
    ActiveSheet.ExportAsFixedFormat Type:=xlTypePDF, Filename:=path, Quality:=xlQualityStandard
    ThisWorkbook.Worksheets("WBR").Select
End Sub
