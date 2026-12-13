"""Real Paper API: issue, list, withdraw and verify KMS-signed certificates."""
import base64
import csv
import hashlib
import io
import json
import os
import re
import time
import uuid

import boto3
from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError

from pdf import build_pdf

table = boto3.resource("dynamodb").Table(os.environ["TABLE"])
kms = boto3.client("kms")
s3 = boto3.client("s3")

KEY_ID = os.environ["KEY_ID"]
BUCKET = os.environ["BUCKET"]
SITE_URL = os.environ["SITE_URL"].rstrip("/")
SENDER = os.environ.get("SENDER", "")

SIGNED_FIELDS = ("id", "name", "event", "issuer", "date", "pdf_sha256")
PUBLIC_FIELDS = ("id", "name", "event", "issuer", "date", "status", "issued_at", "revoked_at", "reason")
ID_RE = re.compile(r"^[0-9a-f]{12}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_BULK = 200


# ---------- helpers ----------
def resp(code, body):
    return {
        "statusCode": code,
        "headers": {"content-type": "application/json"},
        "body": json.dumps(body, default=lambda o: int(o)),  # DynamoDB Decimals -> int
    }


def body_of(event):
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode()
    return json.loads(raw)


def owner_of(event):
    return event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"]


def api_url_of(event):
    return f"https://{event['requestContext']['domainName']}"


def clean(value, limit=80):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def validate(data):
    rec = {k: clean(data.get(k)) for k in ("name", "event", "issuer", "date")}
    missing = [k for k, v in rec.items() if not v]
    if missing:
        raise ValueError("Missing: " + ", ".join(missing))
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", rec["date"]):
        raise ValueError("Date must look like YYYY-MM-DD")
    return rec


def canonical(rec):
    """The exact bytes that get signed: only the fields that prove the certificate."""
    return json.dumps({k: rec[k] for k in SIGNED_FIELDS}, sort_keys=True, separators=(",", ":")).encode()


def public(item):
    return {k: item[k] for k in PUBLIC_FIELDS if k in item}


def send_email(to, rec, api_url):
    pdf_url = f"{api_url}/pdf/{rec['id']}"
    verify_url = f"{SITE_URL}/verify.html?id={rec['id']}"
    text = (
        f"Hi {rec['name']},\n\n{rec['issuer']} has issued you a certificate for {rec['event']}.\n\n"
        f"Download: {pdf_url}\nAnyone can check it is genuine here: {verify_url}\n\n- Real Paper"
    )
    boto3.client("ses").send_email(
        Source=SENDER,
        Destination={"ToAddresses": [to]},
        Message={"Subject": {"Data": f"Your certificate: {rec['event']}"}, "Body": {"Text": {"Data": text}}},
    )


def issue_one(data, owner, api_url):
    """Build PDF -> hash it -> sign with KMS -> store PDF in S3 and record in DynamoDB -> optional email."""
    rec = validate(data)
    rec["id"] = uuid.uuid4().hex[:12]
    pdf = build_pdf(rec, f"{SITE_URL}/verify.html?id={rec['id']}")
    rec["pdf_sha256"] = hashlib.sha256(pdf).hexdigest()
    sig = kms.sign(KeyId=KEY_ID, Message=canonical(rec), MessageType="RAW",
                   SigningAlgorithm="ECDSA_SHA_256")["Signature"]
    s3.put_object(Bucket=BUCKET, Key=f"certs/{rec['id']}.pdf", Body=pdf, ContentType="application/pdf")
    item = {**rec, "signature": base64.b64encode(sig).decode(), "owner": owner,
            "status": "VALID", "issued_at": int(time.time())}
    table.put_item(Item=item)
    result = public(item)
    email = clean(data.get("email"), 120)  # used once to send, never stored
    if email and SENDER:
        if not EMAIL_RE.match(email):
            result["email"] = "skipped: invalid address"
        elif not api_url:
            result["email"] = "skipped: API URL unavailable"
        else:
            try:
                send_email(email, rec, api_url)
                result["email"] = "sent"
            except ClientError as e:
                result["email"] = "failed: " + e.response["Error"]["Message"]
    return result


# ---------- handlers ----------
def issue(event, _ctx):
    try:
        return resp(201, issue_one(body_of(event), owner_of(event), api_url_of(event)))
    except ValueError as e:
        return resp(400, {"error": str(e)})


def list_certs(event, _ctx):
    owner, items, kwargs = owner_of(event), [], {}
    while True:
        page = table.scan(FilterExpression=Attr("owner").eq(owner), **kwargs)
        items += [public(i) for i in page["Items"]]
        if "LastEvaluatedKey" not in page:
            break
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    items.sort(key=lambda i: i.get("issued_at", 0), reverse=True)
    return resp(200, {"items": items})


def revoke(event, _ctx):
    cid = (event.get("pathParameters") or {}).get("id", "")
    if not ID_RE.match(cid):
        return resp(400, {"error": "Bad certificate ID"})
    try:
        reason = clean(body_of(event).get("reason"), 200) or "Not given"
    except ValueError:
        return resp(400, {"error": "Bad JSON"})
    try:
        table.update_item(
            Key={"id": cid},
            UpdateExpression="SET #s = :w, revoked_at = :t, reason = :r",
            ConditionExpression="#o = :o AND #s = :v",
            ExpressionAttributeNames={"#s": "status", "#o": "owner"},
            ExpressionAttributeValues={":w": "WITHDRAWN", ":t": int(time.time()), ":r": reason,
                                       ":o": owner_of(event), ":v": "VALID"},
        )
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return resp(404, {"error": "Not found, not yours, or already withdrawn"})
        raise
    return resp(200, {"id": cid, "status": "WITHDRAWN"})


def verify(event, _ctx):
    cid = ((event.get("pathParameters") or {}).get("id") or "").lower()
    item = table.get_item(Key={"id": cid}).get("Item") if ID_RE.match(cid) else None
    if not item:
        return resp(404, {"status": "NOT_FOUND"})
    try:
        valid = kms.verify(KeyId=KEY_ID, Message=canonical(item), MessageType="RAW",
                           Signature=base64.b64decode(item["signature"]),
                           SigningAlgorithm="ECDSA_SHA_256")["SignatureValid"]
    except ClientError as e:
        if e.response["Error"]["Code"] != "KMSInvalidSignatureException":
            raise
        valid = False
    out = public(item)
    out["pdf_sha256"] = item["pdf_sha256"]
    out["status"] = "TAMPERED" if not valid else ("WITHDRAWN" if item["status"] == "WITHDRAWN" else "GENUINE")
    return resp(200, out)


def pdf_link(event, _ctx):
    cid = ((event.get("pathParameters") or {}).get("id") or "").lower()
    if not ID_RE.fullmatch(cid):
        return resp(404, {"error": "Not found"})
    if not table.get_item(Key={"id": cid}, ConsistentRead=True).get("Item"):
        return resp(404, {"error": "Not found"})
    url = s3.generate_presigned_url(
        "get_object",
        Params={
            "Bucket": BUCKET,
            "Key": f"certs/{cid}.pdf",
            "ResponseContentType": "application/pdf",
            "ResponseContentDisposition": f'inline; filename="certificate-{cid}.pdf"',
        },
        ExpiresIn=300,
    )
    return {"statusCode": 302, "headers": {"location": url}}


def bulk_start(event, _ctx):
    try:
        data = body_of(event)
        meta = validate({**data, "name": "x"})
        meta.pop("name")
    except ValueError as e:
        return resp(400, {"error": str(e)})
    rows = []
    for r in csv.reader(io.StringIO(str(data.get("csv") or ""))):
        if not r or not r[0].strip() or r[0].strip().lower() == "name":
            continue
        rows.append({"name": clean(r[0]), "email": clean(r[1], 120) if len(r) > 1 else ""})
    if not rows:
        return resp(400, {"error": "No names found. Use one 'name,email' per line."})
    if len(rows) > MAX_BULK:
        return resp(400, {"error": f"Max {MAX_BULK} rows per upload"})
    meta["api"] = api_url_of(event)
    run = boto3.client("stepfunctions").start_execution(
        stateMachineArn=os.environ["BULK_ARN"],
        input=json.dumps({"owner": owner_of(event), "meta": meta, "rows": rows}),
    )
    return resp(202, {"count": len(rows), "execution": run["executionArn"].split(":")[-1]})


def bulk_row(event, _ctx):
    """Called by Step Functions for each CSV row."""
    try:
        meta = event["meta"]
        cert = issue_one({**meta, **event["row"]}, event["owner"], meta.get("api"))
        return {"ok": True, "id": cert["id"], "email": cert.get("email", "")}
    except ValueError as e:
        return {"ok": False, "name": event["row"].get("name"), "error": str(e)}
