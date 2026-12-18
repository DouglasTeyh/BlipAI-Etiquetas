from __future__ import annotations

"""Cliente HTTP para o Webhook BlipAI e watcher contínuo em QThread."""

import json
import threading
import urllib.error
import urllib.parse
import urllib.request

from PyQt5.QtCore import QThread, pyqtSignal as Signal

from etiquetas_app.config import API_TOKEN_PADRAO, API_URL_PADRAO, USER_AGENT, escrever_erro
from etiquetas_app.pplb import parse_copies
from etiquetas_app.product_parser import normalize_product


class ApiError(RuntimeError):
    """Erro explícito de comunicação ou resposta inválida da API de etiquetas."""


class ApiClient:
    """Cliente thread-safe para os endpoints /api/etiquetas/*."""

    def __init__(self, api_url: str = API_URL_PADRAO, api_token: str = API_TOKEN_PADRAO):
        self._lock = threading.Lock()
        self._api_url = (api_url or API_URL_PADRAO).strip().rstrip("/")
        self._api_token = (api_token or API_TOKEN_PADRAO).strip()

    def update_credentials(self, api_url: str, api_token: str) -> None:
        with self._lock:
            self._api_url = (api_url or API_URL_PADRAO).strip().rstrip("/")
            self._api_token = (api_token or API_TOKEN_PADRAO).strip()

    def credentials(self) -> tuple[str, str]:
        with self._lock:
            return self._api_url, self._api_token

    def _request_json(self, path: str, method: str = "GET", payload: dict | None = None, timeout: int = 30) -> dict:
        api_url, api_token = self.credentials()
        if not api_url or not api_token:
            raise ApiError("URL da API e token nao configurados.")

        url = f"{api_url}{path}"
        headers = {
            "Authorization": f"Bearer {api_token}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as error:
            detail = ""
            try:
                detail = error.read().decode("utf-8", errors="ignore").strip()
            except Exception:
                pass
            raise ApiError(f"HTTP {error.code}: {detail or error.reason}") from error
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as error:
            raise ApiError(str(error)) from error

    def fetch_queue(self, esperar: bool = False, timeout: int = 70) -> list[dict]:
        """Busca todas as páginas da fila de etiquetas pendentes no Webhook."""
        itens: list[dict] = []
        page = 1
        while True:
            path = f"/api/etiquetas/produtos?pagina={page}&limite=100"
            if esperar and page == 1:
                path += "&esperar=1"
            body = self._request_json(path, method="GET", timeout=timeout)
            produtos = body.get("data", [])
            if not isinstance(produtos, list):
                raise ApiError("Resposta invalida da API: campo 'data' nao e lista.")

            for raw_product in produtos:
                if not isinstance(raw_product, dict):
                    continue
                product = normalize_product(raw_product)
                fila_id = str(product.get("fila_id", "") or "").strip()
                if not fila_id:
                    continue
                if "copies" not in product or product.get("copies") in (None, "", 0, "0"):
                    product["copies"] = parse_copies(product)
                else:
                    try:
                        cur_copies = max(1, int(float(product.get("copies") or 1)))
                    except (TypeError, ValueError):
                        cur_copies = 1
                    # Se API enviou copies=1 padrão mas há estoque > 1, usa o estoque
                    qty_raw = product.get("quantity")
                    if cur_copies == 1 and qty_raw not in (None, "", 0, "0"):
                        try:
                            cur_copies = max(1, int(float(qty_raw)))
                        except (TypeError, ValueError):
                            pass
                    product["copies"] = cur_copies
                itens.append(product)

            if not body.get("tem_mais") or not produtos:
                break
            page += 1
        return itens

    def confirm_items(self, produtos: list[dict], timeout: int = 30) -> dict:
        """Confirma (remove da fila pendente no Webhook) os itens informados."""
        itens: list[dict] = []
        seen_ids: set[str] = set()
        for product in produtos:
            fila_id = str(product.get("fila_id", "") or "").strip()
            if not fila_id or fila_id in seen_ids:
                continue
            seen_ids.add(fila_id)
            itens.append({
                "fila_id": fila_id,
                "name": str(product.get("name", "") or "")[:80],
            })

        if not itens:
            return {"ok": True, "confirmados": 0}

        return self._request_json(
            "/api/etiquetas/produtos/confirmar",
            method="POST",
            payload={"itens": itens},
            timeout=timeout,
        )

    def fetch_stats(self, timeout: int = 20) -> dict:
        """Consulta estatísticas da fila e impressões no Webhook."""
        return self._request_json("/api/etiquetas/stats", method="GET", timeout=timeout)

    def search_products(self, termo: str, limite: int = 30, timeout: int = 25) -> list[dict]:
        """Busca produtos no catálogo integrado do Bling pelo nome, SKU ou código."""
        query = urllib.parse.urlencode({"termo": str(termo or "").strip(), "limite": int(limite)})
        body = self._request_json(f"/api/etiquetas/produtos/busca?{query}", method="GET", timeout=timeout)
        raw_list = body.get("data", []) if isinstance(body, dict) else body
        if not isinstance(raw_list, list):
            raise ApiError("Resposta invalida da busca de produtos.")
        return [normalize_product(item) for item in raw_list if isinstance(item, dict)]

    def enrich_product_metadata(self, product: dict, cache: dict | None = None) -> dict:
        """Busca estoque e imagem no Bling quando faltarem na fila da API."""
        has_img = bool(str(product.get("image_url") or "").strip())
        has_qty = product.get("quantity") not in (None, "")
        if has_img and has_qty:
            return {}

        sku = str(product.get("sku") or "").strip()
        pid = str(product.get("id") or "").strip()
        barcode = str(product.get("barcode") or "").strip()
        name = str(product.get("name") or "").strip()
        termo = sku or barcode or name
        if not termo:
            return {}

        cache_key = f"{pid}|{sku.lower()}|{termo.lower()}"
        matched = cache.get(cache_key) if cache is not None else None
        if matched is None:
            try:
                candidates = self.search_products(termo, limite=5, timeout=10)
            except ApiError:
                return {}
            sku_low = sku.lower()
            for cand in candidates:
                cand_id = str(cand.get("id") or "").strip()
                cand_sku = str(cand.get("sku") or "").strip().lower()
                if (pid and cand_id == pid) or (sku_low and cand_sku == sku_low):
                    matched = cand
                    break
            if matched is None and len(candidates) == 1:
                matched = candidates[0]
            if matched is None:
                matched = {}
            if cache is not None:
                cache[cache_key] = matched

        if not matched:
            return {}

        updates: dict = {}
        if not has_img and matched.get("image_url"):
            updates["image_url"] = matched["image_url"]
        if not has_qty and matched.get("quantity") not in (None, ""):
            updates["quantity"] = matched["quantity"]
        return updates


class ApiWatcher(QThread):
    """Thread única de sincronização inicial e long-polling com a API."""

    connected_changed = Signal(bool, str)
    queue_synced = Signal(list, bool)  # (items, is_full_sync)
    stats_updated = Signal(dict)

    def __init__(self, api_client: ApiClient, parent=None):
        super().__init__(parent)
        self.api_client = api_client
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()

    def trigger_sync(self) -> None:
        """Acorda o loop (se dormindo) para sincronizar imediatamente."""
        self._wake_event.set()

    def stop(self) -> None:
        """Sinaliza encerramento gracioso da thread."""
        self._stop_event.set()
        self._wake_event.set()

    def run(self) -> None:
        initial_done = False
        while not self._stop_event.is_set():
            self._wake_event.clear()
            try:
                is_full = not initial_done
                items = self.api_client.fetch_queue(esperar=not is_full)
                if self._stop_event.is_set():
                    break
                self.connected_changed.emit(True, "API conectada")
                self.queue_synced.emit(items, is_full)
                initial_done = True

                try:
                    stats = self.api_client.fetch_stats(timeout=15)
                    if not self._stop_event.is_set():
                        self.stats_updated.emit(stats)
                except ApiError:
                    pass
            except ApiError as error:
                if self._stop_event.is_set():
                    break
                escrever_erro(f"API watcher: {error}")
                self.connected_changed.emit(False, str(error))
                self._wake_event.wait(timeout=5.0)
