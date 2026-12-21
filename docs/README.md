# DecoyAI — מסמכי עבודה ותוכניות

כל התוכניות והמסמכים של הבנייה נמצאים כאן, **תיקייה אחת לכל חלק**.
הקוד נשאר תחת `nodes/`. כאן רק תוכניות, החלטות והסברים.

**בכל פעם שיושבים לעבוד:** קוראים קודם את טבלת "איפה אנחנו" למטה, ואחר כך את `plan.md` של החלק שעובדים עליו.

---

## איפה אנחנו

עודכן לאחרונה: **21.12.2026** (אלון)

| חלק | אחראי | קוד | מצב | הצעד הבא |
|---|---|---|---|---|
| **Filter** | אלון | `nodes/filterNode` | גמור. 179 טסטים עוברים | Stage 5 (שילוב) נעשה עכשיו דרך ה-pipeline |
| **Parser** | דניאל | `nodes/parserNode` | Increment 1 גמור. 129 עוברים, 13 skipped | Increment 2: MIME alternatives וקישורים |
| **Pipeline (LangGraph)** | אלון + דניאל | `nodes/pipeline` | Phase A גמור חוץ מציור Mermaid. Phase B נפתח 21.12 | Phase A צעד 8 (Mermaid), ואז **B0**: החלטות עם דניאל |
| **סוכנים (Linguistic, Attacker, Verification)** | — | — | placeholders ב-Phase B. סוכנים אמיתיים ב-Phase C (נעול) | אחרי Phase B ובחירת ספק LLM |
| **Orchestrator** | — | — | כלל פשוט ב-Phase B. LLM ב-Phase C (נעול) | אחרי Phase B |
| **UI (mock mail client)** | — | — | לא התחיל | — |

---

## מבנה התיקייה

```
docs/
├── README.md                  this file: where we are + index
├── filter/
│   ├── plan.md                stages and checkboxes
│   ├── instructions.md        rules, decisions log, open decisions
│   └── *.pdf                  Hebrew explanations per stage, run guide, summary
├── parser/
│   ├── implementation-plan.md increments and acceptance checks
│   ├── decision-log.md        decisions and experiments
│   └── normalized-email-v1.md the output contract (read by a Parser test)
└── pipeline/
    ├── plan.md                phases A/B/C with checkboxes (the main plan now)
    ├── phase-b-guide-he.md    step-by-step explanation of Phase B
    └── langgraph-work-plan-he.pdf  Hebrew explanation of Phase A
```

**כלל: חלק חדש = תיקייה חדשה כאן.** כשמתחילים חלק חדש (למשל סוכן אמיתי ב-Phase C, ה-UI, ה-History Store):
1. פותחים `docs/<part>/` עם `plan.md` משלו: צעדים עם checkboxes ו-"Check" לכל צעד, באותו סגנון כמו `docs/pipeline/plan.md`.
2. מוסיפים שורה לטבלה "איפה אנחנו".
3. כל המסמכים של החלק (תוכניות, מדריכים, PDF-ים, החלטות) נשמרים בתיקייה שלו, אף פעם לא תחת `nodes/`.

הכלל כתוב גם ב-`CLAUDE.md`, כך ש-Claude ב-Cursor עובד לפיו.

---

## נוהל סנכרון (אלון ודניאל)

**בתחילת ישיבת עבודה:**
1. `git pull` על הענף שעובדים עליו.
2. קוראים את "איפה אנחנו" ואת `plan.md` של החלק. הצעד הנוכחי = **הצעד הראשון שלא מסומן**.

**בסוף ישיבת עבודה:**
1. מסמנים ב-`plan.md` את הצעדים שה-Check שלהם עבר.
2. מעדכנים את השורה של החלק בטבלה "איפה אנחנו" ואת התאריך.
3. החלטה חדשה → נכתבת ביומן ההחלטות ב-`CLAUDE.md` (ברמת הפרויקט), או ב-`instructions.md` / `decision-log.md` של החלק.
4. commit ו-push, כדי שהשני יראה.

**עוזרי AI (Claude ב-Cursor, Claude בצ'אט)** לא חולקים זיכרון. מבחינתם, מה שלא כתוב בקבצים האלה לא קרה.
