from flask import Flask, jsonify
from flask_cors import CORS
from config import Config
from db import ensure_indexes, get_db
from routes.dashboard import dashboard_bp
from routes.employees import employees_bp
from routes.brands import brands_bp
from routes.processes import processes_bp
from routes.pods import pods_bp
from routes.availability import availability_bp
from routes.rules import rules_bp
from routes.rosters import rosters_bp


def create_app(init_indexes=True):
    app = Flask(__name__)
    app.config.from_object(Config)

    CORS(
        app,
        resources={r"/api/*": {"origins": "*"}},
        supports_credentials=False,
    )

    if init_indexes:
        try:
            ensure_indexes(get_db())
        except Exception as exc:
            app.logger.warning(f"Could not ensure MongoDB indexes on startup: {exc}")

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(employees_bp)
    app.register_blueprint(brands_bp)
    app.register_blueprint(processes_bp)
    app.register_blueprint(pods_bp)
    app.register_blueprint(availability_bp)
    app.register_blueprint(rules_bp)
    app.register_blueprint(rosters_bp)

    @app.route("/api/health", methods=["GET"])
    def health():
        try:
            db = get_db()
            db.command("ping")
            return jsonify({"status": "ok", "database": "connected"})
        except Exception as exc:
            return jsonify({"status": "error", "database": str(exc)}), 500

    @app.errorhandler(404)
    def not_found(err):
        return jsonify({"error": "Resource not found"}), 404

    @app.errorhandler(500)
    def server_error(err):
        return jsonify({"error": "Internal server error"}), 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=Config.PORT, debug=Config.DEBUG)
