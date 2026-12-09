Attribute VB_Name = "CapitalModel"
'===============================================================================
' CapitalModel.bas - optional macros for excel/CapitalModel.xlsx
'
' The workbook works without this module: every result is a worksheet formula
' or a pasted value. The macros only save a few clicks.
'
' HOW TO IMPORT
'   1. Open CapitalModel.xlsx in Excel.
'   2. Developer tab -> Visual Basic (or Alt+F11).
'      (If the Developer tab is hidden: File -> Options -> Customize Ribbon,
'      tick "Developer".)
'   3. In the Visual Basic editor: File -> Import File... and choose this file
'      (CapitalModel.bas). A module named "CapitalModel" appears under Modules.
'   4. Back in Excel: File -> Save As, file type "Excel Macro-Enabled Workbook
'      (*.xlsm)". An .xlsx file cannot store macros.
'   5. Run a macro with Alt+F8, or from the Immediate window (Ctrl+G), e.g.
'         SwitchScenario "reserve_deterioration"
'
' Regenerating the workbook with `python -m pccap excel` writes a new .xlsx
' without macros; import this file again into the new workbook.
'
' MACROS
'   SwitchScenario name  set the Scenario cell to one of the scenarios in the
'                        table on sheet Stress and recalculate
'   ChooseScenario       ask for a scenario name, then call SwitchScenario
'   RecalculateAll       full recalculation of every formula in the workbook
'   ExportResults        write the Summary headline table and the BSCR result
'                        table to two CSV files next to the workbook
'
' The macros find their cells through the workbook's defined names (SCENARIO,
' SCENARIO_LIST, SUMMARY_HEADLINE, SUMMARY_BSCR), written by the generator
' pccap/report/excel.py. They change one cell (the Scenario cell) and write
' two CSV files; they change no setting and call nothing outside Excel.
'
' STATUS: this module was reviewed by reading but has NOT been executed. See
' docs/excel_notes.md, section "What was not verified".
'===============================================================================
Option Explicit

Private Const NAME_SCENARIO As String = "SCENARIO"
Private Const NAME_SCENARIO_LIST As String = "SCENARIO_LIST"
Private Const NAME_HEADLINE As String = "SUMMARY_HEADLINE"
Private Const NAME_BSCR As String = "SUMMARY_BSCR"

' Set the Scenario cell (defined name SCENARIO, sheet Inputs) to ScenarioName
' and recalculate. ScenarioName must be one of the names in the scenario table
' on sheet Stress (defined name SCENARIO_LIST); the comparison ignores case.
' If the name is not in the table nothing is changed and a message is shown.
Public Sub SwitchScenario(ByVal ScenarioName As String)
    Dim target As Range
    Dim list As Range
    Dim pos As Variant

    Set target = NamedRange(NAME_SCENARIO)
    Set list = NamedRange(NAME_SCENARIO_LIST)
    If target Is Nothing Or list Is Nothing Then Exit Sub

    pos = Application.Match(Trim$(ScenarioName), list, 0)
    If IsError(pos) Then
        MsgBox "Unknown scenario '" & ScenarioName & "'." & vbCrLf & _
               "Valid names: " & JoinColumn(list), vbExclamation, "CapitalModel"
        Exit Sub
    End If

    ' write the name exactly as it is spelled in the table
    target.Value = CStr(list.Cells(CLng(pos), 1).Value)
    RecalculateAll
End Sub

' Ask for a scenario name and switch to it. Shows the valid names in the prompt.
Public Sub ChooseScenario()
    Dim list As Range
    Dim target As Range
    Dim answer As String

    Set target = NamedRange(NAME_SCENARIO)
    Set list = NamedRange(NAME_SCENARIO_LIST)
    If target Is Nothing Or list Is Nothing Then Exit Sub

    answer = InputBox("Scenario name:" & vbCrLf & JoinColumn(list), "CapitalModel", CStr(target.Value))
    If Len(Trim$(answer)) = 0 Then Exit Sub       ' cancelled or left empty
    SwitchScenario answer
End Sub

' Recalculate every formula in all open workbooks and rebuild the dependency
' tree (the same as Ctrl+Alt+Shift+F9). Use after pasting new values.
Public Sub RecalculateAll()
    Application.CalculateFullRebuild
End Sub

' Write two CSV files into the folder of the workbook:
'   <workbook name>_summary.csv   the headline table on sheet Summary
'   <workbook name>_bscr.csv      the BSCR by module table on sheet Summary,
'                                 followed by one row with the active scenario
' Existing files with these names are overwritten. Numbers are written with a
' period as the decimal separator whatever the regional settings; text is
' quoted. The workbook must have been saved once so that it has a folder.
Public Sub ExportResults()
    Dim folder As String
    Dim stem As String
    Dim dotPos As Long
    Dim headline As Range
    Dim modules As Range
    Dim scenario As Range

    folder = ThisWorkbook.Path
    If Len(folder) = 0 Then
        MsgBox "Save the workbook first; the CSV files are written next to it.", vbExclamation, "CapitalModel"
        Exit Sub
    End If

    Set headline = NamedRange(NAME_HEADLINE)
    Set modules = NamedRange(NAME_BSCR)
    Set scenario = NamedRange(NAME_SCENARIO)
    If headline Is Nothing Or modules Is Nothing Or scenario Is Nothing Then Exit Sub

    RecalculateAll

    stem = ThisWorkbook.Name
    dotPos = InStrRev(stem, ".")
    If dotPos > 1 Then stem = Left$(stem, dotPos - 1)

    If Not WriteRangeAsCsv(headline, folder & Application.PathSeparator & stem & "_summary.csv", "") Then Exit Sub
    If Not WriteRangeAsCsv(modules, folder & Application.PathSeparator & stem & "_bscr.csv", _
                           CsvField("scenario") & "," & CsvField(scenario.Value)) Then Exit Sub

    MsgBox "Wrote " & stem & "_summary.csv and " & stem & "_bscr.csv to " & folder, vbInformation, "CapitalModel"
End Sub

'-------------------------------------------------------------------------------
' helpers
'-------------------------------------------------------------------------------

' Range of a workbook-level defined name in this workbook, or Nothing (with a
' message) if the name is missing, e.g. because the module was imported into a
' different workbook.
Private Function NamedRange(ByVal DefinedName As String) As Range
    Dim result As Range

    On Error Resume Next
    Set result = ThisWorkbook.Names(DefinedName).RefersToRange
    On Error GoTo 0

    If result Is Nothing Then
        MsgBox "Defined name '" & DefinedName & "' was not found in " & ThisWorkbook.Name & "." & vbCrLf & _
               "Import this module into the workbook generated by `python -m pccap excel`.", _
               vbExclamation, "CapitalModel"
    End If
    Set NamedRange = result
End Function

' The non-empty cells of a one-column range as "a, b, c".
Private Function JoinColumn(ByVal Source As Range) As String
    Dim cell As Range
    Dim text As String

    For Each cell In Source.Cells
        If Len(CStr(cell.Value)) > 0 Then
            If Len(text) > 0 Then text = text & ", "
            text = text & CStr(cell.Value)
        End If
    Next cell
    JoinColumn = text
End Function

' Write the values of Source to FilePath as comma-separated text, one line per
' row, then ExtraLine if it is not empty. Returns True on success.
Private Function WriteRangeAsCsv(ByVal Source As Range, ByVal FilePath As String, ByVal ExtraLine As String) As Boolean
    Dim fileNo As Integer
    Dim isOpen As Boolean
    Dim r As Long
    Dim c As Long
    Dim lineText As String

    On Error GoTo Failed
    fileNo = FreeFile
    Open FilePath For Output As #fileNo
    isOpen = True

    For r = 1 To Source.Rows.Count
        lineText = ""
        For c = 1 To Source.Columns.Count
            If c > 1 Then lineText = lineText & ","
            lineText = lineText & CsvField(Source.Cells(r, c).Value)
        Next c
        Print #fileNo, lineText
    Next r
    If Len(ExtraLine) > 0 Then Print #fileNo, ExtraLine

    Close #fileNo
    WriteRangeAsCsv = True
    Exit Function

Failed:
    If isOpen Then Close #fileNo
    MsgBox "Could not write " & FilePath & ": " & Err.Description, vbExclamation, "CapitalModel"
    WriteRangeAsCsv = False
End Function

' One CSV field: numbers with a period as decimal separator, error values as
' #ERROR, empty cells as nothing, everything else as quoted text.
Private Function CsvField(ByVal Value As Variant) As String
    Dim text As String

    If IsError(Value) Then
        CsvField = "#ERROR"
    ElseIf IsEmpty(Value) Then
        CsvField = ""
    Else
        Select Case VarType(Value)
            Case vbInteger, vbLong, vbSingle, vbDouble, vbCurrency, vbDecimal
                text = Trim$(Str$(Value))                 ' Str$ always uses a period
                If Left$(text, 1) = "." Then text = "0" & text
                If Left$(text, 2) = "-." Then text = "-0" & Mid$(text, 2)
                CsvField = text
            Case vbBoolean
                CsvField = IIf(Value, "TRUE", "FALSE")
            Case Else
                CsvField = """" & Replace(CStr(Value), """", """""") & """"
        End Select
    End If
End Function
