from . import core as C
from . import quality as Q
from . import visual


def upsert(c, rel, sig, sha, values, version, error, run, color=None, embedding=None):
    c.execute(
        """INSERT INTO files(path,size,mtime,ctime,inode,sha,phash,width,height,sharp,quality,exif,analysis,error,seen,present,color,embedding,retry_at)
      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?) ON CONFLICT(path) DO UPDATE SET
      size=excluded.size,mtime=excluded.mtime,ctime=excluded.ctime,inode=excluded.inode,sha=excluded.sha,
      phash=excluded.phash,width=excluded.width,height=excluded.height,sharp=excluded.sharp,quality=excluded.quality,
      exif=excluded.exif,analysis=excluded.analysis,error=excluded.error,seen=excluded.seen,present=1,
      color=excluded.color,embedding=excluded.embedding,retry_at=excluded.retry_at""",
        (
            rel,
            *sig,
            sha,
            *values,
            version,
            error,
            run,
            color,
            embedding,
            C.now() + C.integer("RETRY_HOURS", 24, 1, 168) * 3600 if error else 0,
        ),
    )
    visual.changed(c, rel)
    c.execute("DELETE FROM bands WHERE path=?", (rel,))
    c.executemany(
        "INSERT INTO bands VALUES (?,?,?)", ((rel, k, v) for k, v in Q.bands(values[0], embedding))
    )


def add_pair(c, kind, a, b, d=None, color=None, ml=None):
    pid = C.pair_id(kind, a, b)
    c.execute(
        """INSERT INTO pairs(id,kind,a,b,sha_a,sha_b,distance,created,color_distance,ml_similarity) VALUES (?,?,?,?,?,?,?,?,?,?)
      ON CONFLICT(id) DO UPDATE SET active=1,distance=excluded.distance,color_distance=excluded.color_distance,ml_similarity=excluded.ml_similarity""",
        (pid, kind, a["path"], b["path"], a["sha"], b["sha"], d, C.now(), color, ml),
    )
    return pid


def visual_groups(c):
    # Connected components are review clusters, not equivalence classes.
    parent = {}

    def root(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in c.execute(
        "SELECT p.a,p.b FROM pairs p JOIN files a ON a.path=p.a AND a.sha=p.sha_a AND a.present=1 JOIN files b ON b.path=p.b AND b.sha=p.sha_b AND b.present=1 WHERE p.active=1 AND p.kind='similar' AND p.decision='open'"
    ):
        x, y = root(a), root(b)
        if x != y:
            parent[max(x, y)] = min(x, y)
    c.execute("DELETE FROM groups WHERE kind='similar'")
    c.executemany("INSERT INTO groups VALUES (?,?,?)", (("similar", root(x), x) for x in parent))

    C.set_setting(c, "groups_dirty", 0)
