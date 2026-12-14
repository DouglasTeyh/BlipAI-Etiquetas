from __future__ import annotations

"""Descoberta de impressoras Windows, envio RAW via win32print e exportação CSV."""

import csv
import os
import time

from etiquetas_app.config import escrever_erro, get_config_dir

NO_PRINTER_LABEL = "Nenhuma Impressora Encontrada"


def _printer_priority(name: str) -> tuple[int, str]:
    upper = name.upper().strip()
    if upper == "ELGIN":
        return (0, upper)
    if "ELGIN" in upper:
        return (1, upper)
    if "BTP" in upper and "L42" in upper:
        return (2, upper)
    if "BTP" in upper or "L42" in upper:
        return (3, upper)
    if "ARGOX" in upper or "ZEBRA" in upper:
        return (4, upper)
    return (5, upper)


def get_windows_printers() -> list[str]:
    """Lista impressoras instaladas no Windows ordenando térmicas Elgin/BTP-L42 primeiro."""
    printers: list[str] = []
    try:
        import win32print

        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        for printer in win32print.EnumPrinters(flags):
            if printer and len(printer) > 2 and printer[2]:
                printers.append(printer[2])
        if not printers:
            default_printer = win32print.GetDefaultPrinter()
            if default_printer:
                printers.append(default_printer)
    except Exception as error:
        escrever_erro(f"Erro ao listar impressoras: {error}")

    if not printers:
        return [NO_PRINTER_LABEL]

    printers.sort(key=_printer_priority)
    return printers


def get_printer_details(printer_name: str) -> dict:
    """Lê metadados da fila/driver no spooler do Windows sem modificar DEVMODE."""
    try:
        import win32print

        handle = win32print.OpenPrinter(printer_name)
        try:
            info = win32print.GetPrinter(handle, 2)
            return {
                "name": info.get("pPrinterName") or printer_name,
                "driver": info.get("pDriverName") or "(nao informado)",
                "port": info.get("pPortName") or "(nao informado)",
                "datatype": info.get("pDatatype") or "(nao informado)",
                "status": int(info.get("Status", 0)),
                "attributes": int(info.get("Attributes", 0)),
            }
        finally:
            win32print.ClosePrinter(handle)
    except Exception as error:
        escrever_erro(f"Erro ao consultar dados da impressora: {error}")
        return {
            "name": printer_name,
            "driver": "(erro ao consultar)",
            "port": "(erro ao consultar)",
            "datatype": "(erro ao consultar)",
            "status": -1,
            "attributes": 0,
        }


def send_batches_raw(
    printer_name: str,
    streams: list[bytes],
    total_count: int,
    batch_pause: float = 3.0,
    on_progress=None,
) -> None:
    """Envia os lotes diretamente para a impressora térmica como BPLB/RAW."""
    import win32print

    escrever_erro(
        f"Configuracao do papel via DEVMODE ignorada para {printer_name}; "
        "impressao sera enviada diretamente em BPLB/RAW"
    )
    details = get_printer_details(printer_name)
    escrever_erro(f"Impressora: {details['name']}")
    escrever_erro(f"Driver: {details['driver']}")
    escrever_erro(f"Porta: {details['port']}")
    escrever_erro(f"Datatype da fila: {details['datatype']}")

    status = details["status"]
    escrever_erro(
        f"Status da impressora antes de imprimir: {status} "
        f"({'OK' if status == 0 else 'NAO PRONTA'})"
    )
    if status != 0:
        raise RuntimeError(
            f"Impressora {printer_name} nao esta pronta "
            f"(Status={status}). Verifique papel/fita e se esta online."
        )

    total_batches = len(streams)
    for index, stream in enumerate(streams, 1):
        if not stream:
            raise RuntimeError(f"Lote {index} esta vazio. Nenhum dado foi enviado.")

        expected_bytes = len(stream)
        last_error = None

        for attempt in range(3):
            printer_handle = None
            doc_started = False
            page_started = False
            try:
                escrever_erro(
                    f"Iniciando lote {index}/{total_batches} | "
                    f"{expected_bytes} bytes | tentativa {attempt + 1}/3"
                )
                printer_handle = win32print.OpenPrinter(printer_name)
                job_info = f"BlipAI Etiquetas {total_count} etiquetas - lote {index}/{total_batches}"
                job_id = win32print.StartDocPrinter(printer_handle, 1, (job_info, None, "RAW"))
                doc_started = True
                escrever_erro(f"Job criado no spooler: {job_id} | Datatype enviado: RAW")
                win32print.StartPagePrinter(printer_handle)
                page_started = True

                written = win32print.WritePrinter(printer_handle, stream)
                escrever_erro(
                    f"Lote {index}/{total_batches}: WritePrinter aceitou "
                    f"{written}/{expected_bytes} bytes"
                )
                if written != expected_bytes:
                    raise RuntimeError(
                        f"A impressora aceitou somente {written} de {expected_bytes} bytes "
                        f"do lote {index}."
                    )

                win32print.EndPagePrinter(printer_handle)
                page_started = False
                win32print.EndDocPrinter(printer_handle)
                doc_started = False
                escrever_erro(
                    f"Lote {index}/{total_batches} finalizado no spooler. Job enviado: {job_id}"
                )
                last_error = None
                break
            except Exception as error:
                last_error = error
                escrever_erro(
                    f"Lote {index}/{total_batches} FALHOU (tentativa {attempt + 1}/3): {error}"
                )
                if printer_handle is not None:
                    if page_started:
                        try:
                            win32print.EndPagePrinter(printer_handle)
                        except Exception:
                            pass
                    if doc_started:
                        try:
                            win32print.EndDocPrinter(printer_handle)
                        except Exception:
                            pass
                if attempt < 2:
                    time.sleep(3)
            finally:
                if printer_handle is not None:
                    try:
                        win32print.ClosePrinter(printer_handle)
                    except Exception:
                        pass

        if last_error is not None:
            raise last_error

        if on_progress is not None:
            on_progress(index, total_batches, total_count)

        if index < total_batches and batch_pause > 0:
            time.sleep(batch_pause)


def save_printed_csv(itens: list[dict], directory: str | None = None) -> str:
    """Registra etiquetas confirmadas em CSV diário."""
    target_dir = directory or get_config_dir()
    caminho = os.path.join(target_dir, f"impressos_{time.strftime('%Y%m%d')}.csv")
    novo = not os.path.exists(caminho)
    with open(caminho, "a", encoding="utf-8-sig", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=";")
        if novo:
            escritor.writerow(["quando", "fila_id", "nome"])
        quando = time.strftime("%Y-%m-%d %H:%M:%S")
        for item in itens:
            escritor.writerow([
                quando,
                item.get("fila_id", ""),
                item.get("name", ""),
            ])
    return caminho
