def log_action(cur, user_id, action_type, details=""):
    cur.execute(
        "INSERT INTO action_log (user_id, action_type, details) "
        "VALUES (%s, %s, %s);",
        (user_id, action_type, details),
    )
