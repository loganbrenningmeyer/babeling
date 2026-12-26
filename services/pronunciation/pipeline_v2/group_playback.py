"""Resolve grouped reader spans to an ordered sequence of whole takes.

The caller supplies group IDs in reading order, including repeated IDs when
both members of one sentence are selected. Unaffected passages keep their
original single-row retrieval path.
"""


def sequence(db, language, voice, group_ids):
    result = []
    for gid in dict.fromkeys(group_ids):
        rows = db.execute(
            """select t.ordinal,r.id,r.lookup,t.pause_ms
          from playback_take t join request r on r.id=t.request
          join playback_group g on g.id=t.group_id
          where t.group_id=? and g.lang=? and t.voice=? and r.lang=g.lang
          and t.voice=r.voice and r.kind='passage' order by t.ordinal""",
            (gid, language, voice),
        ).fetchall()
        if not rows or [r[0] for r in rows] != list(range(len(rows))):
            raise ValueError("Missing group or narrator")
        result.extend(
            {
                "group_id": gid,
                "ordinal": i,
                "request": rid,
                "lookup": k,
                "pause_ms": pause,
            }
            for i, rid, k, pause in rows
        )
    return result


def at(db, language, voice, location, offset):
    ids = db.execute(
        """select m.group_id from playback_member m
       join playback_group g on g.id=m.group_id
       where g.lang=? and m.location=? and m.lo<=? and ?<m.hi""",
        (language, location, offset, offset),
    ).fetchall()
    if len(ids) > 1:
        raise ValueError("Overlapping reader groups")
    return sequence(db, language, voice, [x[0] for x in ids])
