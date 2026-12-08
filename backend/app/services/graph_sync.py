from app.db.neo4j import neo4j_conn
from app.models.transaction import Transaction
from app.core.config import settings
from sqlalchemy.orm import Session, selectinload


def clear_graph():
    if settings.GRAPH_BACKEND == "postgres":
        return
    query = """
    MATCH (n)
    DETACH DELETE n
    """
    neo4j_conn.execute_write(query)


def sync_transaction_to_graph(transaction: Transaction):
    if settings.GRAPH_BACKEND == "postgres":
        return  # PostgreSQL graph reads the committed relationships directly.
    sender = transaction.sender_account
    receiver = transaction.receiver_account
    device = transaction.device
    merchant = transaction.merchant

    query = """
    MERGE (sender:Account {id: $sender_id})
    SET sender.account_number = $sender_account_number,
        sender.holder_name = $sender_holder_name,
        sender.risk_level = $sender_risk_level

    MERGE (receiver:Account {id: $receiver_id})
    SET receiver.account_number = $receiver_account_number,
        receiver.holder_name = $receiver_holder_name,
        receiver.risk_level = $receiver_risk_level

    MERGE (trx:Transaction {id: $transaction_id})
    SET trx.reference = $transaction_reference,
        trx.amount = $amount,
        trx.currency = $currency,
        trx.channel = $channel,
        trx.status = $status,
        trx.fraud_score = $fraud_score,
        trx.risk_level = $risk_level,
        trx.source_country = $source_country,
        trx.destination_country = $destination_country

    MERGE (sender)-[:SENT]->(trx)
    MERGE (trx)-[:RECEIVED_BY]->(receiver)

    MERGE (sourceCountry:Country {code: $source_country})
    MERGE (destCountry:Country {code: $destination_country})
    MERGE (trx)-[:FROM_COUNTRY]->(sourceCountry)
    MERGE (trx)-[:TO_COUNTRY]->(destCountry)
    """

    params = {
        "sender_id": str(sender.id),
        "sender_account_number": sender.account_number,
        "sender_holder_name": sender.holder_name,
        "sender_risk_level": sender.risk_level,
        "receiver_id": str(receiver.id),
        "receiver_account_number": receiver.account_number,
        "receiver_holder_name": receiver.holder_name,
        "receiver_risk_level": receiver.risk_level,
        "transaction_id": str(transaction.id),
        "transaction_reference": transaction.transaction_reference,
        "amount": float(transaction.amount),
        "currency": transaction.currency,
        "channel": transaction.channel,
        "status": transaction.status,
        "fraud_score": float(transaction.fraud_score),
        "risk_level": transaction.risk_level,
        "source_country": transaction.source_country,
        "destination_country": transaction.destination_country,
    }

    neo4j_conn.execute_write(query, params)

    if device:
        device_query = """
        MATCH (trx:Transaction {id: $transaction_id})
        MERGE (device:Device {id: $device_id})
        SET device.fingerprint = $device_fingerprint,
            device.device_type = $device_type,
            device.os = $device_os,
            device.browser = $device_browser,
            device.ip_address = $device_ip_address,
            device.risk_level = $device_risk_level,
            device.is_blacklisted = $device_is_blacklisted
        MERGE (trx)-[:USED_DEVICE]->(device)
        """

        neo4j_conn.execute_write(
            device_query,
            {
                "transaction_id": str(transaction.id),
                "device_id": str(device.id),
                "device_fingerprint": device.device_fingerprint,
                "device_type": device.device_type,
                "device_os": device.os,
                "device_browser": device.browser,
                "device_ip_address": device.ip_address,
                "device_risk_level": device.risk_level,
                "device_is_blacklisted": device.is_blacklisted,
            },
        )

    if merchant:
        merchant_query = """
        MATCH (trx:Transaction {id: $transaction_id})
        MERGE (merchant:Merchant {id: $merchant_id})
        SET merchant.name = $merchant_name,
            merchant.category = $merchant_category,
            merchant.country_code = $merchant_country_code,
            merchant.risk_level = $merchant_risk_level,
            merchant.is_blacklisted = $merchant_is_blacklisted
        MERGE (trx)-[:PAID_TO]->(merchant)
        """

        neo4j_conn.execute_write(
            merchant_query,
            {
                "transaction_id": str(transaction.id),
                "merchant_id": str(merchant.id),
                "merchant_name": merchant.name,
                "merchant_category": merchant.category,
                "merchant_country_code": merchant.country_code,
                "merchant_risk_level": merchant.risk_level,
                "merchant_is_blacklisted": merchant.is_blacklisted,
            },
        )


def _postgres_records(db: Session, limit: int, risk_level: str | None):
    query = db.query(Transaction).options(
        selectinload(Transaction.sender_account), selectinload(Transaction.receiver_account),
        selectinload(Transaction.device), selectinload(Transaction.merchant),
    )
    if risk_level:
        query = query.filter(Transaction.risk_level == risk_level)
    records = []
    for trx in query.order_by(Transaction.fraud_score.desc()).limit(limit).all():
        def account(value):
            return {"id": str(value.id), "holder_name": value.holder_name,
                    "account_number": value.account_number, "risk_level": value.risk_level}

        device = trx.device
        merchant = trx.merchant
        records.append({
            "a": account(trx.sender_account), "b": account(trx.receiver_account),
            "trx": {"id": str(trx.id), "reference": trx.transaction_reference,
                    "amount": float(trx.amount), "currency": trx.currency,
                    "fraud_score": float(trx.fraud_score), "risk_level": trx.risk_level,
                    "status": trx.status},
            "d": {"id": str(device.id), "fingerprint": device.device_fingerprint,
                  "risk_level": device.risk_level, "is_blacklisted": device.is_blacklisted,
                  "ip_address": device.ip_address} if device else None,
            "m": {"id": str(merchant.id), "name": merchant.name,
                  "risk_level": merchant.risk_level, "category": merchant.category,
                  "country_code": merchant.country_code,
                  "is_blacklisted": merchant.is_blacklisted} if merchant else None,
            "sc": {"code": trx.source_country}, "dc": {"code": trx.destination_country},
        })
    return records


def get_graph_data(limit: int = 50, risk_level: str | None = None, db: Session | None = None):
    risk_filter = ""
    if risk_level:
        risk_filter = "WHERE trx.risk_level = $risk_level"

    query = f"""
    MATCH path = (a:Account)-[:SENT]->(trx:Transaction)-[:RECEIVED_BY]->(b:Account)
    {risk_filter}
    OPTIONAL MATCH (trx)-[:USED_DEVICE]->(d:Device)
    OPTIONAL MATCH (trx)-[:PAID_TO]->(m:Merchant)
    OPTIONAL MATCH (trx)-[:FROM_COUNTRY]->(sc:Country)
    OPTIONAL MATCH (trx)-[:TO_COUNTRY]->(dc:Country)
    RETURN a, trx, b, d, m, sc, dc
    ORDER BY trx.fraud_score DESC
    LIMIT $limit
    """

    records = _postgres_records(db, limit, risk_level) if settings.GRAPH_BACKEND == "postgres" else neo4j_conn.execute_read(
        query,
        {
            "limit": limit,
            "risk_level": risk_level,
        },
    )

    nodes = {}
    edges = []

    def add_node(node_id: str, label: str, data: dict):
        if node_id not in nodes:
            nodes[node_id] = {
                "id": node_id,
                "label": label,
                **data,
            }

    def add_edge(source: str, target: str, label: str):
        edges.append(
            {
                "id": f"{source}-{label}-{target}",
                "source": source,
                "target": target,
                "label": label,
            }
        )

    for record in records:
        account_sender = record["a"]
        trx = record["trx"]
        account_receiver = record["b"]
        device = record["d"]
        merchant = record["m"]
        source_country = record["sc"]
        destination_country = record["dc"]

        sender_id = f"account-{account_sender['id']}"
        trx_id = f"transaction-{trx['id']}"
        receiver_id = f"account-{account_receiver['id']}"

        add_node(
            sender_id,
            "Account",
            {
                "title": account_sender.get("holder_name"),
                "risk_level": account_sender.get("risk_level"),
                "account_number": account_sender.get("account_number"),
            },
        )

        add_node(
            receiver_id,
            "Account",
            {
                "title": account_receiver.get("holder_name"),
                "risk_level": account_receiver.get("risk_level"),
                "account_number": account_receiver.get("account_number"),
            },
        )

        add_node(
            trx_id,
            "Transaction",
            {
                "title": trx.get("reference"),
                "amount": trx.get("amount"),
                "currency": trx.get("currency"),
                "fraud_score": trx.get("fraud_score"),
                "risk_level": trx.get("risk_level"),
                "status": trx.get("status"),
            },
        )

        add_edge(sender_id, trx_id, "SENT")
        add_edge(trx_id, receiver_id, "RECEIVED_BY")

        if device:
            device_id = f"device-{device['id']}"
            add_node(
                device_id,
                "Device",
                {
                    "title": device.get("fingerprint"),
                    "risk_level": device.get("risk_level"),
                    "is_blacklisted": device.get("is_blacklisted"),
                    "ip_address": device.get("ip_address"),
                },
            )
            add_edge(trx_id, device_id, "USED_DEVICE")

        if merchant:
            merchant_id = f"merchant-{merchant['id']}"
            add_node(
                merchant_id,
                "Merchant",
                {
                    "title": merchant.get("name"),
                    "risk_level": merchant.get("risk_level"),
                    "category": merchant.get("category"),
                    "country_code": merchant.get("country_code"),
                },
            )
            add_edge(trx_id, merchant_id, "PAID_TO")

        if source_country:
            source_country_id = f"country-{source_country['code']}"
            add_node(
                source_country_id,
                "Country",
                {
                    "title": source_country.get("code"),
                    "code": source_country.get("code"),
                },
            )
            add_edge(trx_id, source_country_id, "FROM_COUNTRY")

        if destination_country:
            destination_country_id = f"country-{destination_country['code']}"
            add_node(
                destination_country_id,
                "Country",
                {
                    "title": destination_country.get("code"),
                    "code": destination_country.get("code"),
                },
            )
            add_edge(trx_id, destination_country_id, "TO_COUNTRY")

    return {
        "source": settings.GRAPH_BACKEND,
        "nodes": list(nodes.values()),
        "edges": edges,
    }
