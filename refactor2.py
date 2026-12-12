"""
Скрипт #3: удаление старых функций и исправление penalty loop.
"""
with open("C:/python/MilkGram/miner.py", "r", encoding="utf-8") as f:
    lines = f.readlines()

# Delete lines 4763-5609 (0-indexed) - old stats functions
del lines[4763:5610]

# Remove daily_stats_report task from main()
for i, line in enumerate(lines):
    if "asyncio.create_task(daily_stats_report())" in line:
        del lines[i]
        print(f"Removed daily_stats_report task at line {i+1}")
        break

# ============================================================
# Fix sponsor_penalty_loop - simplify, only send notification ONCE
# ============================================================
old_penalty_loop = '''async def sponsor_penalty_loop():
    while True:
        try:
            now = int(time.time())
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute(
                    """
                    SELECT
                        user_id,
                        sponsor_links,
                        piarflow_links,
                        active_message_id,
                        unsubscribed_links,
                        sponsor_penalty_notified,
                        sponsors_active
                    FROM users
                    WHERE
                        (is_active = 1 AND mine_end_ts > ?)
                        OR sponsor_penalty_notified = 1
                        OR sponsors_active > 0
                        OR sponsors_unsubscribed > sponsors_returned
                    """,
                    (now,),
                )
                users = await cur.fetchall()
            for (
                user_id,
                sponsor_links_json,
                piarflow_links_json,
                active_message_id,
                unsubscribed_links_json,
                penalty_notified,
                sponsors_active,
            ) in users:
                violation = await detect_sponsor_violations(
                    bot,
                    user_id,
                    sponsor_links_json,
                    piarflow_links_json,
                    unsubscribed_links_json,
                )
                if violation["has_violation"]:
                    async with aiosqlite.connect(DB_PATH) as db:
                        if violation["is_new_violation"]:
                            new_count = len(violation["new_unsubscribed"])
                            active_drop = 0
                            if violation["new_unsubscribed"]:
                                current_links = parse_json_list(sponsor_links_json)
                                pf_new = [
                                    l for l in violation["new_unsubscribed"]
                                    if l != OWN_CHANNELS_PENALTY_KEY
                                ]
                                active_drop = len([
                                    l for l in pf_new if l in current_links
                                ])
                                if OWN_CHANNELS_PENALTY_KEY in violation["new_unsubscribed"]:
                                    active_drop += 1
                            await db.execute(
                                """
                                UPDATE users
                                SET
                                    speed_x2_until = 0,
                                    is_active = 0,
                                    mine_end_ts = ?,
                                    sponsor_checked_until = 0,
                                    sponsors_unsubscribed = sponsors_unsubscribed + ?,
                                    sponsors_active = MAX(0, sponsors_active - ?),
                                    unsubscribed_links = ?
                                WHERE user_id = ?
                                """,
                                (
                                    now,
                                    new_count,
                                    active_drop,
                                    json.dumps(
                                        list(dict.fromkeys(
                                            parse_json_list(unsubscribed_links_json)
                                            + violation["new_unsubscribed"]
                                        )),
                                        ensure_ascii=False,
                                    ),
                                    user_id,
                                ),
                            )
                            for item in violation["new_unsubscribed"]:
                                stat_type = (
                                    "own"
                                    if item == OWN_CHANNELS_PENALTY_KEY
                                    else "piarflow"
                                )
                                await db.execute(
                                    """
                                    INSERT INTO subscription_stats
                                    (user_id, type, action, created_at)
                                    VALUES (?, ?, 'unsubscribed', ?)
                                    """,
                                    (user_id, stat_type, now),
                                )
                        should_notify = not penalty_notified
                        if should_notify:
                            await db.execute(
                                "UPDATE users SET sponsor_penalty_notified = 1 WHERE user_id = ?",
                                (user_id,),
                            )
                        await db.commit()
                    if should_notify:
                        await notify_sponsor_penalty(
                                bot,
                                user_id,
                                active_message_id,
                                violation["remaining_sponsors"],
                                violation["show_my_channels"],
                            )
                else:
                    async with aiosqlite.connect(DB_PATH) as db:
                        await process_24h_completions(db, user_id, now)
                        if penalty_notified:
                            await db.execute(
                                """
                                UPDATE users
                                SET
                                    sponsor_penalty_notified = 0,
                                    unsubscribed_links = '[]'
                                WHERE user_id = ?
                                """,
                                (user_id,),
                            )
                        await db.commit()
        except Exception:
            traceback.print_exc()
        await asyncio.sleep(SPONSOR_PENALTY_CHECK_INTERVAL)'''

new_penalty_loop = '''async def sponsor_penalty_loop():
    while True:
        try:
            now = int(time.time())
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute("""
                    SELECT user_id, sponsor_links, piarflow_links, active_message_id,
                           unsubscribed_links, sponsor_penalty_notified, sponsors_active
                    FROM users
                    WHERE (is_active = 1 AND mine_end_ts > ?)
                       OR sponsor_penalty_notified = 1
                       OR sponsors_active > 0
                       OR sponsors_unsubscribed > sponsors_returned
                """, (now,))
                users = await cur.fetchall()
            for (user_id, sl_json, pf_json, msg_id, unsub_json, penalty_notified, sp_active) in users:
                violation = await detect_sponsor_violations(bot, user_id, sl_json, pf_json, unsub_json)
                async with aiosqlite.connect(DB_PATH) as db:
                    if violation["has_violation"]:
                        if violation["is_new_violation"] and not penalty_notified:
                            new_count = len(violation["new_unsubscribed"])
                            active_drop = 0
                            if violation["new_unsubscribed"]:
                                current_links = parse_json_list(sl_json)
                                pf_new = [l for l in violation["new_unsubscribed"] if l != OWN_CHANNELS_PENALTY_KEY]
                                active_drop = len([l for l in pf_new if l in current_links])
                                if OWN_CHANNELS_PENALTY_KEY in violation["new_unsubscribed"]:
                                    active_drop += 1
                            await db.execute("""
                                UPDATE users SET speed_x2_until=0, is_active=0, mine_end_ts=?,
                                    sponsor_checked_until=0, sponsors_unsubscribed=sponsors_unsubscribed+?,
                                    sponsors_active=MAX(0,sponsors_active-?), unsubscribed_links=?,
                                    sponsor_penalty_notified=1
                                WHERE user_id=?
                            """, (now, new_count, active_drop,
                                json.dumps(list(dict.fromkeys(parse_json_list(unsub_json)+violation["new_unsubscribed"])), ensure_ascii=False),
                                user_id))
                            for item in violation["new_unsubscribed"]:
                                st = "own" if item == OWN_CHANNELS_PENALTY_KEY else "piarflow"
                                await db.execute("INSERT INTO subscription_stats (user_id,type,action,created_at) VALUES (?,'unsubscribed',?,?)", (user_id, st, now))
                            await db.commit()
                            await notify_sponsor_penalty(bot, user_id, msg_id, violation["remaining_sponsors"], violation["show_my_channels"])
                    else:
                        await process_24h_completions(db, user_id, now)
                        if penalty_notified:
                            await db.execute("UPDATE users SET sponsor_penalty_notified=0, unsubscribed_links='[]' WHERE user_id=?", (user_id,))
                        await db.commit()
        except Exception:
            traceback.print_exc()
        await asyncio.sleep(SPONSOR_PENALTY_CHECK_INTERVAL)'''

# Find and replace
content = "".join(lines)
if old_penalty_loop in content:
    content = content.replace(old_penalty_loop, new_penalty_loop)
    print("Penalty loop replaced!")
else:
    print("WARNING: Could not find old penalty loop for replacement!")

# ============================================================
# Also fix check_sponsors_background in hearts.py if needed
# (it was also found in hearts.py)
# ============================================================

with open("C:/python/MilkGram/miner.py", "w", encoding="utf-8") as f:
    f.write(content)

print(f"Done! {len(content)} chars, approx {content.count(chr(10))} lines")
