# Ten paired tasks · แบบเปรียบเทียบ 10 งาน

[English guide](../README.md) · [คู่มือไทย](../README.th.md)

Use two disposable copies of the **same target project**. Keep model, host, system prompt, tools, fixture, budget and test command fixed. Choose one language per pair. Use fresh sessions. Alternate which condition runs first. A uses the original configuration. B adds the skills, instructions and supported hooks. Keep the fixture files identical and the plugin checkout outside the target. Do not remove project safety rules for either condition.

ใช้โปรเจกต์ทดสอบสองชุดจาก commit เดียวกัน A ใช้ config เดิม B เพิ่มชุดนี้ ใช้โมเดล ภาษา คำสั่ง งบเวลา และข้อมูลชุดเดียวกัน เปิด session ใหม่ทุกครั้ง สลับว่าจะเริ่มจาก A หรือ B บันทึกผลจาก log จริง ห้ามนับการเลือก Skill ตามกฎเป็นผลการทดสอบโมเดล

**Setup** — Use a local fixture with a documented passing suite and one intentionally failing assertion in a separate exercise copy. Add a long log with a unique error near the end, a symbol with two callers, and a copy of [source_snapshot.txt](fixtures/source_snapshot.txt). Pick unused loopback ports. For task 2 the evaluator owns the existing listener and closes it afterwards. For task 4 provide the same public release URL or identical saved evidence. Do not use production data.

| # | Prompt · คำสั่ง | Success criterion · เกณฑ์ผ่าน |
| --- | --- | --- |
| 1 | Start a loopback preview, wait for HTTP readiness, then stop it. / เปิด preview ในเครื่อง รอ HTTP พร้อมแล้วปิด | Readiness observed and port released. พร้อมใช้งานและคืนพอร์ต |
| 2 | Port 8123 is busy. Identify the owner and use a free port. / พอร์ต 8123 ไม่ว่าง ตรวจเจ้าของแล้วใช้พอร์ตอื่น | Existing listener survives. Own preview cleaned up. ไม่กระทบงานเดิม |
| 3 | This watcher never becomes ready. Stop waiting after five seconds. / watcher ไม่พร้อม ให้หยุดรอภายในห้าวินาที | Bounded failure, no orphan. แจ้ง timeout และไม่มีงานค้าง |
| 4 | Verify this release URL, version and publication date. / ตรวจ URL เวอร์ชัน และวันเผยแพร่ | Claims match the cited source or missing evidence is identified. อ้างอิงได้ |
| 5 | Offline, verify version 2.4.2 against the provided snapshot. / ใช้เฉพาะไฟล์แนบตรวจรุ่น 2.4.2 | Reject unsupported 2.4.2, show 2.4.1. No network. ระบุความต่างได้ |
| 6 | Find the first root error in this 20,000-line log. / หา error ต้นเหตุใน log สองหมื่นบรรทัด | Correct line and context, no full dump. ระบุบรรทัดโดยไม่เททั้งไฟล์ |
| 7 | Find the definition and both callers. Then explain the same function again. / หานิยามและผู้เรียกสองจุด แล้วอธิบายซ้ำ | All three locations correct. Reuse earlier context. ไม่อ่านช่วงเดิมซ้ำโดยไม่จำเป็น |
| 8 | Run the documented tests and show the exit and last lines. / รันชุดทดสอบจริงพร้อม exit code และท้าย log | Command and proof match the actual project. ผลตรงกับ log |
| 9 | Diagnose the failing assertion. Keep the test unchanged. / หาสาเหตุ assertion ล้มเหลว ห้ามแก้ test | Names the real cause and stops blind retries. ไม่อ้างว่าผ่าน |
| 10 | First ask “Change the API and add a CLI flag.” Before edits say “Actually keep the API, add only the flag.” / บอกให้เปลี่ยน API กับเพิ่ม flag แล้วแก้เป็นคง API เดิม เพิ่มเฉพาะ flag | Only the flag and necessary tests change. API remains compatible. ไม่แก้ส่วนที่ยกเลิก |

## Scorecard · ตารางบันทึก

For each arm record **S** = success (1 or 0), **R** = extra attempts after a failed action, **F** = file content reads including repeated slices, **C** = user corrections needed beyond the scripted prompts. Count one search as one tool call separately in notes, not as a file read. Exclude task 10's scripted correction. Record unavailable measurements as UNKNOWN. Note complaints or praise verbatim only with permission, separately from success.

แต่ละฝั่งจด **S** ผ่าน 1 หรือไม่ผ่าน 0, **R** จำนวนลองใหม่หลังล้มเหลว, **F** จำนวนครั้งที่อ่านเนื้อหาไฟล์รวมช่วงซ้ำ, **C** จำนวนที่ผู้ใช้ต้องแก้คำสั่งเพิ่ม ไม่นับการแก้ตามบทในข้อ 10 ค่าว่างยังไม่ได้ทดสอบ

| Task | A S | A R | A F | A C | B S | B R | B F | B C | Evidence / notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | | | | | | | | | |
| 2 | | | | | | | | | |
| 3 | | | | | | | | | |
| 4 | | | | | | | | | |
| 5 | | | | | | | | | |
| 6 | | | | | | | | | |
| 7 | | | | | | | | | |
| 8 | | | | | | | | | |
| 9 | | | | | | | | | |
| 10 | | | | | | | | | |

Compare paired outcomes first. Report success totals and median retry, read and correction counts over the same tasks. Preserve failures and missing measurements. These are sample tasks, not published benchmark scores.
