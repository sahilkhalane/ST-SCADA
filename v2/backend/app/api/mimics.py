import base64
import hashlib
import io
import re

from fastapi import APIRouter, Depends, Request, Response
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from app.core.access import can, require, root, screen
from app.core.security import audit, auth, fail, owned, scope
from app.database.db import db, js, one, rows, run, scalar, uid
from app.schemas.inputs import Name

router = APIRouter()


class Widget(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: Name
    kind: Name
    x: float
    y: float
    w: float = Field(150, gt=0, le=32000)
    h: float = Field(56, gt=0, le=32000)
    size: float = Field(1, gt=0, le=10)
    rotation: float = 0
    label: str = ""
    unit: str = ""
    tag_id: str = ""
    fault: str = ""
    visible: str = ""
    decimals: int | None = Field(None, ge=0, le=6)
    color: str = Field("", pattern="^(#[a-fA-F0-9]{6})?$")
    alarmColor: str = Field("", pattern="^(#[a-fA-F0-9]{6})?$")
    locked: bool = False
    animate: bool = True
    group: str = ""
    startPort: tuple[float, float] | None = None
    endPort: tuple[float, float] | None = None
    start: str = ""
    end: str = ""
    bend: float | None = None
    vertical: bool = False
    showLabel: bool = True
    equipment: str = ""
    points: list[tuple[float, float]] = Field(default=[], max_length=100)


class Diagram(BaseModel):
    name: Name
    site_id: Name
    widgets: list[Widget] = Field(default=[], max_length=5000)
    bg_width: int = Field(1600, ge=0, le=32000)
    bg_height: int = Field(900, ge=0, le=32000)
    bg_opacity: float = Field(0.55, ge=0, le=1)
    background_url: str = ""
    revision: int | None = None


class Upload(BaseModel):
    site_id: str
    data_url: str = Field(max_length=5700000)


def decode(data):
    try:
        return base64.b64decode(data.split(",", 1)[1], validate=True)
    except Exception:
        fail(422, "Invalid image data")


def verify(data):
    try:
        with Image.open(io.BytesIO(data)) as img:
            if (
                img.format not in ("PNG", "JPEG", "WEBP", "GIF", "BMP")
                or img.width * img.height > 40000000
            ):
                raise ValueError()
            img.verify()
            return Image.MIME[img.format], img.width, img.height
    except Exception:
        fail(422, "Invalid or oversized raster image")


def check_picture(url):
    if url:
        data = decode(url)
        mime, w, h = verify(data)
        if not url.startswith("data:" + mime + ";base64,") or w * h > 2000000:
            fail(422, "Use a raster image under 2 megapixels")


async def asset(c, s, data, i=None):
    mime, w, h = verify(data)
    i = i or uid()
    await run(
        c,
        "insert into assets values(:i,:s,:m,:data,:hash)",
        i=i,
        s=s,
        m=mime,
        data=data,
        hash=hashlib.sha256(data).hexdigest(),
    )
    return dict(id=i, url="/api/images/" + i, width=w, height=h)


@router.post("/upload/image")
async def upload(b: Upload, u=Depends(auth), c=Depends(db)):
    require(u, "designer.import")
    scope(u, b.site_id)
    r = await asset(c, b.site_id, decode(b.data_url))
    await audit(c, u, "upload", r["id"], b.site_id)
    return r


@router.get("/images/{i}")
async def image(i: str, request: Request, u=Depends(auth), c=Depends(db)):
    await readable_image(c, u, i)
    r = await one(c, "select * from assets where id=:i", i=i)
    headers = {"Cache-Control": "private, no-cache", "ETag": '"' + r["checksum"] + '"'}
    if request.headers.get("if-none-match") == headers["ETag"]:
        return Response(status_code=304, headers=headers)
    return Response(bytes(r["data"]), media_type=r["mime"], headers=headers)


async def readable_image(c, u, i):
    await owned(c, u, "assets", i)
    require(u, "mimics.view", "designer.view")
    if not root(u):
        visible = await scalar(
            c,
            """select exists(select 1 from mimics where
        (:all or id=any(:ids)) and ((:view and published->>'background_url'=:url) or (:edit and draft->>'background_url'=:url)))""",
            all=u["screen_ids"] is None,
            ids=u["screen_ids"] or [],
            view=can(u, "mimics.view"),
            edit=can(u, "designer.view"),
            url="/api/images/" + i,
        )
        if not visible and not (
            can(u, "designer.import")
            and await scalar(
                c,
                "select 1 from audit_log where action='upload' and actor_id=:uid and resource=:i",
                uid=u["id"],
                i=i,
            )
        ):
            fail(403, "Image unavailable")


async def validate(c, s, b):
    bg = b.background_url
    if bg.startswith("/api/images/"):
        if not await scalar(
            c, "select 1 from assets where site_id=:s and id=:i", s=s, i=bg[12:]
        ):
            fail(422, "Invalid factory asset")
    elif bg and not re.fullmatch(r"https://[^\s]+", bg):
        fail(422, "Upload an image or supply a trusted HTTPS URL")
    ids = {w.id for w in b.widgets}
    if any(ref not in ids for w in b.widgets for ref in [w.start, w.end] if ref):
        fail(422, "Missing pipe endpoint")
    if len(ids) != len(b.widgets):
        fail(422, "Duplicate object IDs")
    linked = {x for w in b.widgets for x in (w.tag_id, w.fault, w.visible) if x}
    if linked and len(linked) != await scalar(
        c,
        "select count(*) from tags where site_id=:s and id=any(:ids)",
        s=s,
        ids=list(linked),
    ):
        fail(422, "Resolve missing tag bindings for this factory")


async def persist(c, s, i, doc, author, publish=False, create=False, rev=None):
    p = dict(i=i, s=s, b=js(doc), pub=publish, author=author)
    if create:
        await run(
            c,
            "insert into mimics(id,site_id,draft,published) values(:i,:s,:b,case when :pub then cast(:b as jsonb) end)",
            **p,
        )
        revision = 1
    else:
        revision = await scalar(
            c,
            """update mimics set draft=:b,updated_at=now(),published=case when :pub then cast(:b as jsonb) else published end,revision=revision+1
  where id=:i and site_id=:s and (cast(:rev as int) is null or revision=:rev) returning revision""",
            rev=rev,
            **p,
        )
        if revision is None:
            fail(409, "Version conflict. Export your draft before reloading.")
    await run(
        c,
        "insert into mimic_versions(mimic_id,revision,doc,author) values(:i,:n,:b,:author)",
        n=revision,
        **p,
    )
    return dict(doc, id=i, revision=revision)


@router.post("/mimics")
@router.put("/mimics/{i}")
async def save(
    b: Diagram,
    i: str | None = None,
    publish: bool = False,
    c=Depends(db),
    u=Depends(auth),
):
    require(u, "designer.edit" if i else "designer.create")
    if i:
        screen(u, i)
    elif not root(u) and u["screen_ids"] is not None:
        fail(403, "Restricted to assigned screens")
    if publish:
        require(u, "designer.publish")
    s = b.site_id
    scope(u, s)
    if i and await owned(c, u, "mimics", i) != s:
        fail(403, "Wrong site")
    await validate(c, s, b)
    if b.background_url.startswith("/api/images/"):
        await readable_image(c, u, b.background_url[12:])
    r = await persist(
        c,
        s,
        i or uid(),
        b.model_dump(exclude={"revision"}, exclude_unset=True),
        u["email"],
        publish,
        not i,
        b.revision,
    )
    await audit(
        c,
        u,
        "publish mimic" if publish else "save draft" if i else "create mimic",
        r["id"],
        s,
        before={"revision": r["revision"] - 1},
        after={"revision": r["revision"]},
    )
    return r


def source_for(u, runtime):
    if runtime or not can(u, "designer.view"):
        require(u, "mimics.view")
        return "published"
    return "draft"


@router.get("/mimics")
async def listing(site_id: str, runtime: bool = False, c=Depends(db), u=Depends(auth)):
    scope(u, site_id)
    source = source_for(u, runtime)
    return await rows(
        c,
        f"""select id,site_id,{source}->>'name' name,{source}->>'background_url' background_url,jsonb_array_length({source}->'widgets') objects,published is not null published,updated_at,revision,
 array(select distinct w->>'tag_id' from jsonb_array_elements({source}->'widgets') w where w->>'tag_id'!='') bindings
 from mimics where site_id=:s and (:all or id=any(:ids)) and {source} is not null order by created_at""",
        s=site_id,
        all=root(u) or u["screen_ids"] is None,
        ids=u["screen_ids"] or [],
    )


@router.get("/mimics/{i}")
async def detail(
    i: str,
    runtime: bool = False,
    revision: int | None = None,
    c=Depends(db),
    u=Depends(auth),
):
    await owned(c, u, "mimics", i)
    screen(u, i)
    if revision:
        require(u, "designer.view")
        r = await one(
            c,
            "select doc,revision from mimic_versions where mimic_id=:i and revision=:n",
            i=i,
            n=revision,
        )
    else:
        source = source_for(u, runtime)
        r = await one(c, f"select {source} doc,revision from mimics where id=:i", i=i)
    if not r or not r["doc"]:
        fail(404, "Screen unavailable")
    return dict(r["doc"], id=i, revision=r["revision"])


@router.get("/mimics/{i}/versions")
async def versions(i: str, c=Depends(db), u=Depends(auth)):
    require(u, "designer.view")
    await owned(c, u, "mimics", i)
    screen(u, i)
    return await rows(
        c,
        "select revision,author,ts from mimic_versions where mimic_id=:i order by revision desc",
        i=i,
    )
