import os
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from backend.database import init_db
from backend.routes import auth_routes, printer_routes, filament_routes, project_routes, report_routes, ai_routes
from backend.config import APP_ENV

# Initialize tables
init_db()

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    _start_dual_port_forwarder()
    yield

app = FastAPI(
    title="3D Print Cost Calculator & Quoting Engine",
    description="Calculadora Profissional e Sistema de Orçamentos para Impressão 3D",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _start_dual_port_forwarder():
    import socket
    import threading

    main_port = int(os.getenv("PORT", 80))
    alt_port = 8000 if main_port == 80 else 80

    def forward(src, dst):
        try:
            while True:
                data = src.recv(4096)
                if not data:
                    break
                dst.sendall(data)
        except Exception:
            pass
        finally:
            try: src.close()
            except Exception: pass
            try: dst.close()
            except Exception: pass

    def handle_client(client_sock):
        try:
            target_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            target_sock.connect(('127.0.0.1', main_port))
            t1 = threading.Thread(target=forward, args=(client_sock, target_sock), daemon=True)
            t2 = threading.Thread(target=forward, args=(target_sock, client_sock), daemon=True)
            t1.start()
            t2.start()
        except Exception:
            try: client_sock.close()
            except Exception: pass

    def listen_loop():
        try:
            server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(('0.0.0.0', alt_port))
            server.listen(128)
            while True:
                client, _ = server.accept()
                threading.Thread(target=handle_client, args=(client,), daemon=True).start()
        except Exception:
            # If unable to bind (e.g. non-root on local dev), silently pass
            pass

    threading.Thread(target=listen_loop, daemon=True).start()

# Include routers
app.include_router(auth_routes.router)
app.include_router(printer_routes.router)
app.include_router(filament_routes.router)
app.include_router(project_routes.router)
app.include_router(report_routes.router)
app.include_router(ai_routes.router)

# Healthcheck
@app.get("/api/health", tags=["Sistema"])
def health_check():
    return {
        "status": "healthy",
        "environment": APP_ENV,
        "version": "1.0.0",
    }

# Serve frontend static assets
BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/")
    @app.get("/dashboard")
    def serve_index():
        return FileResponse(
            str(FRONTEND_DIR / "dashboard-m3.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/login")
    def serve_login():
        return FileResponse(
            str(FRONTEND_DIR / "login-m3.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/calculator")
    @app.get("/project-editor")
    def serve_calculator():
        return FileResponse(
            str(FRONTEND_DIR / "calculator-m3.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/projects")
    def serve_projects():
        return FileResponse(
            str(FRONTEND_DIR / "projects-m3.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/printers")
    def serve_printers():
        return FileResponse(
            str(FRONTEND_DIR / "printers-m3.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/filaments")
    def serve_filaments():
        return FileResponse(
            str(FRONTEND_DIR / "filaments-m3.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/settings")
    def serve_settings():
        return FileResponse(
            str(FRONTEND_DIR / "settings-m3.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/classic")
    def serve_classic():
        return FileResponse(
            str(FRONTEND_DIR / "index.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/preview")
    def serve_preview():
        return FileResponse(str(FRONTEND_DIR / "preview.html"))

    @app.get("/test-material")
    def serve_test_material():
        return FileResponse(
            str(FRONTEND_DIR / "test-material.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/dashboard-m3")
    def serve_dashboard_m3():
        return FileResponse(
            str(FRONTEND_DIR / "dashboard-m3.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/projects-m3")
    def serve_projects_m3():
        return FileResponse(
            str(FRONTEND_DIR / "projects-m3.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/printers-m3")
    def serve_printers_m3():
        return FileResponse(
            str(FRONTEND_DIR / "printers-m3.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/filaments-m3")
    def serve_filaments_m3():
        return FileResponse(
            str(FRONTEND_DIR / "filaments-m3.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/settings-m3")
    def serve_settings_m3():
        return FileResponse(
            str(FRONTEND_DIR / "settings-m3.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/calculator-m3")
    def serve_calculator_m3():
        return FileResponse(
            str(FRONTEND_DIR / "calculator-m3.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/{catchall:path}")
    def serve_spa(catchall: str):
        # Do not catch API routes
        if catchall == "api" or catchall.startswith("api/"):
            raise HTTPException(status_code=404, detail="Endpoint não encontrado.")
        # If file exists in frontend, serve it safely
        target_path = (FRONTEND_DIR / catchall).resolve()
        if target_path.is_file() and target_path.is_relative_to(FRONTEND_DIR.resolve()):
            return FileResponse(str(target_path))
        # Otherwise fallback to the new Material 3 Dashboard root
        return FileResponse(
            str(FRONTEND_DIR / "dashboard-m3.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=True)
