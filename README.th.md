<div align="center">

# Instructions MutiAgent.md

**คู่มือใช้งานสำหรับ coding agent ขนาดเล็ก**

<kbd>Python 3.9+</kbd> · <kbd>7 Skills</kbd> · <kbd>4 CLI</kbd> · <kbd>MIT</kbd>

[English](README.md) · [ติดตั้ง](#ติดตั้ง) · [ตัวอย่าง AGENTS.md](#หลังติดตั้ง) · [ทดสอบเปรียบเทียบ](evals/COMPARISON.md) · [รายละเอียด Hooks](hooks/README.md)

</div>

ชุดนี้ช่วยให้ agent เช่น DeepSeek-V4.1-Flash เลือกวิธีทำงานตามโจทย์ ใช้คำสั่งของโปรเจกต์จริง และรายงานหลักฐานก่อนสรุปผล ตัว Plugin ไม่เปลี่ยนโมเดล ไม่ตั้งค่า API key และไม่รับประกันคะแนน benchmark

## เกณฑ์เลือกใช้

| ส่วน | ใช้เมื่อใด | ตัวอย่าง |
| --- | --- | --- |
| [AGENTS.md](AGENTS.md) | กฎจำเป็นทุกงาน สั้นกว่า 40 บรรทัด | ยึดขอบเขตล่าสุด ตรวจข้อมูล และรายงานผลจริง |
| Skill | ต้องตัดสินใจตามลักษณะงาน | พอร์ตถูกใช้แล้ว ให้ตรวจเจ้าของก่อนเลือกวิธีจัดการ ระบุทั้งเงื่อนไขเรียกและเงื่อนไขที่ควรข้าม |
| Tool | ต้องทำงานซ้ำแล้วตรวจผลได้ | CLI ตรวจพอร์ต อ่านไฟล์ทีละช่วง หรือคืน exit code |
| Hook | ต้องตรวจ ณ จังหวะที่ host เรียกเครื่องมือหรือกำลังจบงาน | บล็อก dev server ที่จะค้างหน้า terminal ทุก hook มี timeout และปิดได้ |
| Plugin | ต้องแพ็กและลงทะเบียนส่วนต่าง ๆ ให้ host โหลดได้ | รวม Skills, CLI และ Hooks โดยแยกคำสั่งติดตั้งออกจากกฎของโปรเจกต์ |

## ติดตั้ง

ใช้ shell แบบ POSIX และมี `python3` รุ่น 3.9 ขึ้นไปใน PATH เริ่มใน repo นี้ เลือกโฟลเดอร์ใหม่ที่เก็บไว้ระยะยาว ตัวสร้างแพ็กเกจจะปฏิเสธปลายทางที่มีอยู่และไม่แก้ config ของเครื่อง

```sh
python3 -m unittest discover -s evals -v
MARKET="$HOME/guardrails-market"
python3 build_plugin.py "$MARKET"
KIT="$MARKET/plugins/guardrails"
```

จากนั้นเข้าโฟลเดอร์โปรเจกต์ปลายทางใน terminal เดิม เลือกวิธีของ host ที่ใช้ ตรวจรายการซ้ำก่อนติดตั้ง อ่านคำขออนุญาตของ host แล้วเปิด session ใหม่

### Codex

```sh
codex plugin marketplace add "$MARKET"
codex plugin add guardrails@mutiagent-local
```

ติดตั้งใน Codex home ที่กำลังใช้งาน ตรวจสถานะการอนุญาต Hooks ตาม [คู่มือ Codex](https://learn.chatgpt.com/docs/hooks) ถ้าต้องการแค่ Skills ในโปรเจกต์เดียว ใช้วิธีคัดลอกด้านล่างแทน

### Claude Code

```sh
claude plugin validate --strict "$MARKET"
claude plugin marketplace add "$MARKET" --scope local
claude plugin install guardrails@mutiagent-local --scope local
```

### OpenCode v2

```sh
mkdir -p .opencode/plugins
mkdir .opencode/plugins/guardrails && cp -R "$KIT/." .opencode/plugins/guardrails/
```

ลง Skills ตามขั้นถัดไปด้วย `DEST=.opencode/skills` ตัว Plugin ตรวจคำสั่ง shell ผ่าน [permission hook](https://opencode.ai/docs/build/plugins/server) และขอให้ยืนยันเมื่อพบการอ่านไฟล์ใหญ่ด้วย `cat` การตรวจผลก่อนจบงานใช้ CLI ตามคำสั่งใน `AGENTS.md`

### ลงเฉพาะ Skills

เลือกค่า `DEST` หนึ่งบรรทัดตาม host แล้วรันลูปด้านล่าง เก็บรายการ `Added` ไว้ใช้ตอนถอน หากติดตั้ง Plugin บน Codex หรือ Claude Code แล้วให้ข้ามขั้นตอนนี้

| Host | คำสั่ง |
| --- | --- |
| OpenCode v2 | `DEST=.opencode/skills` |
| Cline | `DEST=.cline/skills` |
| VS Code Copilot | `DEST=.github/skills` |
| Codex | `DEST=.agents/skills` |
| Claude Code | `DEST=.claude/skills` |

```sh
mkdir -p "${DEST:?set DEST first}" &&
for src in "$KIT"/skills/*; do
  dest="$DEST/${src##*/}"
  if [ -e "$dest" ] || [ -L "$dest" ]; then
    printf 'Kept existing %s\n' "$dest"
    continue
  fi
  mkdir "$dest" && cp -R "$src/." "$dest/" || break
  printf 'Added %s\n' "$dest"
done
```

## หลังติดตั้ง

ใช้ชื่อ **`AGENTS.md` มี S** ที่ root ของโปรเจกต์ ถ้ายังไม่มีไฟล์ ให้ใช้ [ฉบับเต็ม 29 บรรทัด](AGENTS.md) ถ้ามีอยู่แล้ว ให้เพิ่มเฉพาะบรรทัดที่ขาดจากตัวอย่างนี้ เปลี่ยนบรรทัดสุดท้ายเป็นคำสั่งทดสอบจริงของโปรเจกต์ และคงกฎเดิมไว้

```md
## Agent guardrails
- ตอบเป็นภาษาของผู้ใช้ ยึดข้อแก้ไขล่าสุดและรักษาข้อกำหนดเดิมที่ยังเกี่ยวข้อง
- ใช้ process-control กับ server, watcher และพอร์ต หยุดเฉพาะงานที่เริ่มเอง
- ใช้ bounded-read เมื่อค้น symbol อ่านไฟล์ใหญ่ หรืออ่านช่วงเดิมซ้ำ
- ใช้ web-retrieval เมื่อต้องเช็กข้อมูลปัจจุบันและแหล่งอ้างอิง งดค้นเมื่อผู้ใช้ห้าม
- ใช้ exec-build-test ก่อน build, test, lint และ typecheck
- ใช้ steerability-reanchor เมื่อผู้ใช้แก้ทิศทาง
- ใช้ audit-mode เมื่อตรวจโค้ด และ data-security-ui-qa เมื่องานแตะข้อมูล input, auth หรือ UI
- ใช้ path เต็มของ script ใน Skill ที่เลือก โดยคง cwd ไว้ที่โปรเจกต์
- หลังแก้ไฟล์ให้รันชุดทดสอบจริงผ่าน run_checked.py --verify -- <test argv>
- รายงาน exit code, output ท้ายคำสั่ง, ไฟล์ที่แก้ และส่วนที่ยังไม่ตรวจ
- Project tests: python3 -m unittest discover -s evals -v
```

ถ้ามี `CLAUDE.md` ที่มีผลอยู่แล้ว [Claude Code](https://code.claude.com/docs/en/memory) อาจเลือกไฟล์นั้น ให้เพิ่ม `@AGENTS.md` ใน `CLAUDE.md` ที่ root หนึ่งครั้งถ้ายังไม่ได้ import ห้ามเขียนทับไฟล์เดิม

> **ลองใช้** พิมพ์ “ตรวจเวอร์ชันล่าสุดจากเอกสารทางการ” ควรได้ `web-retrieval` แล้วลอง “สรุปผลทดสอบที่แนบมาโดยไม่ต้องรันซ้ำ” ซึ่งไม่ควรเรียก Skill เพื่อรันคำสั่ง

### ใช้กับภาษาโปรแกรมอื่น

ใส่คำสั่งเดียวกับที่โปรเจกต์ใช้ใน CI หลัง `--` ต้องมี runtime และ dependency ของโปรเจกต์นั้นอยู่แล้ว ตัว runner ส่ง argument ตรงไปยังโปรแกรมโดยไม่เลือกภาษาจากนามสกุลไฟล์

```sh
python3 "$KIT/skills/exec-build-test/scripts/run_checked.py" --verify -- npm test
python3 "$KIT/skills/exec-build-test/scripts/run_checked.py" --verify -- cargo test
python3 "$KIT/skills/exec-build-test/scripts/run_checked.py" --verify -- go test ./...
python3 "$KIT/skills/exec-build-test/scripts/run_checked.py" --verify -- dotnet test
```

โปรเจกต์อื่นใช้คำสั่งของตัวเอง เช่น `./gradlew test`, `swift test` หรือ `ctest --test-dir build` กำหนดคำสั่งที่ยอมรับได้แบบเจาะจงด้วย [GUARDRAILS_TEST_ARGV](hooks/README.md#completion)

## ปิดหรือถอน

เปิด host ใหม่ด้วย `GUARDRAILS_DISABLE=1` เพื่อปิด Hooks ชั่วคราว โดย Skills และกฎในไฟล์ยังอยู่

| Host | วิธีถอน |
| --- | --- |
| Codex | `codex plugin remove guardrails@mutiagent-local` แล้ว `codex plugin marketplace remove mutiagent-local` |
| Claude Code | `claude plugin uninstall guardrails@mutiagent-local --scope local --keep-data` แล้ว `claude plugin marketplace remove mutiagent-local --scope local` |
| OpenCode v2 | ย้ายเฉพาะโฟลเดอร์ที่ติดตั้งไว้ใน `.opencode/plugins/guardrails` ออกนอก path ที่ host ค้นหา แล้วถอน Skills ด้วย |
| Skills ที่คัดลอก | ย้ายเฉพาะโฟลเดอร์ที่ขึ้น `Added` ออกนอก path ของ Skills เก็บรายการ `Kept existing` ไว้ |

นำออกเฉพาะบรรทัดคำสั่งที่เพิ่มเอง แล้วเปิด session ใหม่ ตรวจข้อมูลใน `.agent-guardrails/` ก่อนเก็บแยก อย่านำโฟลเดอร์นี้ขึ้น Git เพราะอาจมี log และคำสั่งของโปรเจกต์

## ขอบเขตที่ตรวจแล้ว

- ทดสอบติดตั้งและถอน Codex กับ Claude Code ใน home ชั่วคราว เช็กการโหลด Plugin ของ OpenCode v2 และทดสอบตัวจัดการ permission ด้วย Node
- Codex กับ Claude Code ทักได้ครั้งเดียวที่ `Stop` เมื่อเห็นการแก้ไฟล์แต่ไม่มีผลทดสอบผ่าน การแก้ผ่าน shell ล้วน ๆ อาจไม่ถูกตรวจ คงการตรวจใน CI ไว้
- ทดสอบบน macOS การใช้จริงกับ DeepSeek, Windows, Cline และ VS Code ยังไม่ได้ยืนยัน ดู [ผลตรวจ](PROGRESS.md) และ [แบบเปรียบเทียบ 10 งาน](evals/COMPARISON.md)
- [ตาราง Skills และเอกสารทางการ](README.md#workflow-map) · [การตั้งค่า Hooks](hooks/README.md) · [MIT](LICENSE)
