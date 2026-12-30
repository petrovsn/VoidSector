import os
import functools
import json
import glob
import configparser

from flask import Flask, jsonify, make_response, request
from flask_cors import CORS

from modules.network.WebsocketController import ConnectionController
from modules.sectorServer import EngineSector_interactor
from modules.ship.projectile_blueprints import ProjectileConstructorController
from modules.physEngine.core import hBodyStatsCalculator
from modules.utils import ConfigLoader, logger

app = Flask(__name__)


def _get_cors_origins():
    try:
        raw = ConfigLoader().get("system.cors_origins")
    except Exception:
        raw = ""
    return [o.strip() for o in raw.split(",") if o.strip()]


cors = CORS(app, resources={r"/*": {"origins": _get_cors_origins()}})
ProjectileConstructorController()

from modules.users_controller import UsersControler, UniversalPasswlrdController
UsersControler()

from modules.utils import CommandLogger
from gevent.pywsgi import WSGIServer

from flask import render_template


def require_admin(f):
    """Защищает /admin/*-маршруты общим ключом из config.ini (security.admin_key)."""
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        try:
            admin_key = ConfigLoader().get("security.admin_key")
        except Exception:
            admin_key = ""
        provided = request.headers.get("X-Admin-Key", "")
        if admin_key and provided != admin_key:
            return make_response(jsonify({"error": "forbidden"}), 403)
        return f(*args, **kwargs)
    return wrapper


#==================================ADMIN========================================================================
@app.route('/', methods=["GET"])
def check_token():
    return make_response(jsonify("helloworld, commander"), 200)


@app.route('/test_html', methods=["GET"])
def test_html():
    return render_template("index.html")


@app.route('/admin/maps', methods=["GET"])
@require_admin
def get_maps():
    map_list = glob.glob("maps/*.json")
    map_list_out = [os.path.basename(m) for m in map_list]
    return make_response(jsonify(map_list_out), 200)


@app.route('/admin/ship_screens', methods=["GET"])
@require_admin
def ship_screens():
    map_list = glob.glob("ship_screens/*.json")
    map_list_out = [os.path.basename(m) for m in map_list]
    return make_response(jsonify(map_list_out), 200)


@app.route('/admin/configs', methods=["GET"])
@require_admin
def get_config_list():
    file_list = glob.glob("configs/*.ini")
    file_list_out = [os.path.basename(f) for f in file_list]
    return make_response(jsonify(file_list_out), 200)


@app.route('/admin/configs/<filename>', methods=["GET"])
@require_admin
def get_config_content(filename):
    safe_name = os.path.basename(filename)
    if not safe_name.endswith(".ini"):
        return make_response(jsonify({"error": "bad filename"}), 400)
    config_data = configparser.ConfigParser()
    config_data.read("configs/" + safe_name)
    output_dict = dict()
    for section in config_data.sections():
        output_dict[section] = dict(config_data.items(section))
    return make_response(jsonify(output_dict), 200)


@app.route('/admin/connections', methods=["GET"])
@require_admin
def get_connections():
    return make_response(jsonify(ConnectionController.connection_ips), 200)


@app.route('/admin/passwords', methods=["GET"])
@require_admin
def get_upasswords():
    return make_response(jsonify(UniversalPasswlrdController().get_upass_status()), 200)


@app.route('/admin/passwords/restore', methods=["GET"])
@require_admin
def clear_upasswords():
    UniversalPasswlrdController().restore()
    return make_response(jsonify({}), 200)


@app.route('/utils/orbital_stats', methods=["GET"])
def orbital_stats():
    r = {}
    tmp = request.headers.get("Body-Description")
    body_descr = json.loads(tmp)
    try:
        stats = hBodyStatsCalculator.get_stats(body_descr)
    except Exception as e:
        logger.warning("orbital_stats failed: %s", repr(e))
        stats = {}
    return make_response(jsonify(stats), 200)


@app.route('/utils/commands_stats', methods=["GET"])
def commands_stats():
    stats = CommandLogger().get_stats()
    return make_response(jsonify(stats), 200)


#==================================USERS========================================================================
@app.route('/users/login', methods=["POST"])
def users_login():
    data = request.get_json(silent=True) or {}
    username = data.get("username") or request.headers.get("Username")
    password = data.get("password") or request.headers.get("Password")
    result = UsersControler().auth(username, password)
    if result:
        return make_response(jsonify(None), 200)
    return make_response(jsonify(None), 403)


@app.route('/users/roles/list', methods=["GET"])
def users_role_list():
    username = request.headers.get("Username")
    result = UsersControler().get_roles_list(username)
    return make_response(jsonify(result), 200)


@app.route('/users/roles/table', methods=["GET"])
def users_role_table():
    result = UsersControler().get_state()
    return make_response(jsonify(result), 200)


@app.route('/users/roles/role', methods=["PUT"])
def users_set_role():
    username = request.headers.get("Username")
    role = request.headers.get("Role")
    state = request.headers.get("State")
    result = UsersControler().set_role(username, role, state)
    return make_response(jsonify(None), 200)


#==================================PROJECTILES========================================================================
@app.route("/projectile_constructor/<ship_id>/blueprints", methods=["GET"])
def ships_blueprints(ship_id):
    blueprints = EngineSector_interactor().get_blueprints(ship_id)
    return make_response(jsonify(blueprints), 200)


@app.route("/projectile_constructor/stats", methods=["GET"])
def get_blueprint_stats():
    blueprint = json.loads(request.headers["blueprint"])
    stats = ProjectileConstructorController().get_stats(blueprint)
    return make_response(jsonify(stats), 200)


#==================================QUEST CONTROLLER========================================================================
@app.route("/quest_controller/get_state", methods=["GET"])
def quest_controller_get_state():
    quest_points_state = EngineSector_interactor().get_quest_point_state()
    return make_response(jsonify(quest_points_state), 200)


#==============================MEDICINE=============================================================
@app.route('/med_states/<shipname>', methods=["GET"])
def get_med_states(shipname):
    med_data = EngineSector_interactor().get_med_states(shipname)
    if not med_data:
        return make_response("no data", 200)
    return render_template("medic.html", hospital=med_data["hospital"], roles=med_data["roles"])


@app.route('/medicine/plague_matrix', methods=["GET"])
def get_plague_matrix():
    matrix = EngineSector_interactor().get_plague_matrix()
    return make_response(jsonify({"plague_matrix": matrix}), 200)


class ServerInteractorFlaskApp:
    def __init__(self):
        pass

    def run_forever(self):
        http_server = WSGIServer(("0.0.0.0", 1924), app)
        http_server.serve_forever()
