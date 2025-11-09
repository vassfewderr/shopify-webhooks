# Shopify Webhooks (FastAPI) — Pronto a usar

Este projeto cria um endpoint HTTPS para receber e validar webhooks da Shopify com HMAC (segurança), fazer idempotência (não processar duplicados) e guardar os eventos numa base local (SQLite).

## Endpoints
- `POST /webhooks/shopify` — receção dos webhooks
- `GET /health` — verificação simples de saúde

## Eventos suportados
- `orders/create`
- `orders/updated`
- `fulfillments/create`
- `fulfillments/update`
- `refunds/create`

## Variáveis de ambiente
- `SHOPIFY_WEBHOOK_SECRET` (obrigatório): o segredo do webhook gerado no Shopify Admin.
- `ALLOWED_SHOP` (opcional): domínio da loja permitido (ex.: `minhaloja.myshopify.com`). Se omitido, aceita de qualquer domínio.
- `DATABASE_URL` (opcional): caminho para SQLite, por defeito `sqlite:///./data.db`.

## Deploy (Railway)
1. Cria um novo projeto no Railway e liga ao teu repositório GitHub com estes ficheiros.
2. Em **Variables**, adiciona:
   - `SHOPIFY_WEBHOOK_SECRET` = (o segredo do webhook)
   - `ALLOWED_SHOP` = (ex.: `tua-loja.myshopify.com`) — opcional mas recomendado
3. Faz deploy. O Railway dá-te um domínio público. O endpoint ficará, por exemplo:
   `https://<teu-projeto>.up.railway.app/webhooks/shopify`

## Configurar na Shopify
1. Vai a **Settings → Notifications → Webhooks → Create webhook**.
2. Escolhe o **Event** (ex.: `orders/create`).
3. **Format**: `JSON`.
4. **URL**: cola o teu endpoint, ex. `https://<teu-projeto>.up.railway.app/webhooks/shopify`.
5. Guarda e usa **Send test notification** para validar.
6. Repete para os restantes tópicos.

## Desenvolvimento local
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export SHOPIFY_WEBHOOK_SECRET="coloca-o-segredo-aqui"
uvicorn main:app --reload --port 3000
```

Para expor na internet temporariamente:
```bash
# noutro terminal
ngrok http 3000
# usa o URL https do ngrok + /webhooks/shopify no Shopify Admin
```

## Estrutura da base de dados (SQLite)
- Tabela `deliveries` — regista cada `webhook_id` recebido (idempotência).
- Tabela `events` — armazena evento normalizado: `topic`, `shop_domain`, `payload_json`, `created_at`.

## Extensões
- Substituir o armazenamento por Postgres/Redis (ajusta `DATABASE_URL` e a função `get_db()`).
- Subir um worker assíncrono para processar as filas (ex.: RQ, Celery) — neste exemplo há um "processador" inline simples e rápido.
