const fs = require("fs");
let content = fs.readFileSync("bots/krug.py", "utf8");

// Find the exact section to replace
const startMarker = "    def fmt_section(title: str, rows: list) -> str:";
const endMarker = "    kb = InlineKeyboardBuilder()";

const startIndex = content.indexOf(startMarker);
const endIndex = content.indexOf(endMarker, startIndex);

if (startIndex === -1 || endIndex === -1) {
    console.log("Markers not found:", startIndex, endIndex);
    process.exit(1);
}

const before = content.substring(0, startIndex);
const after = content.substring(endIndex);

const newFunction = `    def fmt_section(title: str, rows: list) -> str:
        lines = [fmt_header(title)]
        lines.append("─" * 44)
        for r in rows:
            lines.append(r)
        lines.append("─" * 44)
        return "\n".join(lines)

    if not checks:
        text = f"<b>{EMOJI['gift']} Чеков нет</b>"
    else:
        rows = []
        for code, check_type, amount, max_uses, used, expires, created in checks:
            now_iso = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
            is_active = used < max_uses and (not expires or expires > now_iso)
            status = "✅" if is_active else "❌"
            reward_emoji = EMOJI['coin'] if check_type == 'coins' else EMOJI['circle']
            # Format time nicely - handle microseconds
            if expires:
                try:
                    # Handle ISO format with or without microseconds
                    exp_str = expires.split('.')[0]  # Remove microseconds
                    exp_dt = datetime.fromisoformat(exp_str)
                    expires_text = exp_dt.strftime('%d.%m %H:%M')
                except:
                    expires_text = expires
            else:
                expires_text = "бессрочно"
            # Format created time
            try:
                created_str = created.split('.')[0]
                created_dt = datetime.fromisoformat(created_str)
                created_text = created_dt.strftime('%d.%m %H:%M')
            except:
                created_text = created
            rows.append(fmt_row(f"{code[:8]} {amount}{reward_emoji} {status}", f"{used}/{max_uses} {created_text}"))

        first_code = checks[0][0] if checks else ''
        text = (
            f"<b>{EMOJI['gift']} Управление чеками:</b> (стр. {page + 1}/{total_pages})\n\n"
            f"{fmt_section('', rows)}\n\n"
            f"<b>Ссылка:</b> <code>https://t.me/{BOT_USERNAME}?start=check_{first_code}</code>"
        )
        text = "<pre>" + text + "</pre>"

    kb = InlineKeyboardBuilder()`;

fs.writeFileSync("bots/krug.py", before + newFunction + after, "utf8");
console.log("Done");
