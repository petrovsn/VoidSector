import { ip } from "../configs/configs";

const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
const host = window.location.host;

let path2server_ws = `${protocol}//${host}/VoidSector/ws/`;
let path2server_http = `${window.location.origin}/VoidSector/api`;

let websocket = null
let input_message_string = ""
let input_message_last_timestamp = null
let input_message_last_json = {}

// статус соединения: "connecting" | "connected" | "disconnected" | "error"
let websocket_status = "connecting"
let reconnect_attempts = 0
const PING_INTERVAL_MS = 5000
const STALE_TIMEOUT_MS = 10000

export function get_websocket_status() {
    return websocket_status
}

function set_status(status) {
    websocket_status = status
}

export function addEventListener(f) {
    if (websocket) websocket.addEventListener("message", f)
}
export function removeEventListener(f) {
    if (websocket) websocket.removeEventListener("message", f)
}

function parse_message_to_json() {
    try {
        input_message_last_json = {}
        let tmp_json = JSON.parse(input_message_string)
        if (tmp_json) input_message_last_json = tmp_json
    }
    catch (error) {
        console.log("parse_message_to_json", error)
        input_message_last_json = {}
    }
}

function receive_message({ data }) {
    input_message_string = data
    input_message_last_timestamp = new Date()
    parse_message_to_json()
}

function open_websocket() {
    set_status("connecting")
    const ws = new WebSocket(path2server_ws)
    ws.addEventListener("message", receive_message)
    ws.addEventListener("open", () => {
        set_status("connected")
        reconnect_attempts = 0
        flush_pending_control()
    })
    ws.addEventListener("close", () => {
        set_status("disconnected")
    })
    ws.addEventListener("error", () => {
        set_status("error")
    })
    return ws
}

websocket = open_websocket()

function check_connection_and_update() {
    const now = Date.now()
    const last = (input_message_last_timestamp instanceof Date)
        ? input_message_last_timestamp.getTime()
        : 0
    const stale = (last !== 0) && (now - last > STALE_TIMEOUT_MS)

    if (websocket && websocket.readyState === 1 && !stale) {
        flush_pending_control()
        send_command("connection", "admin", "ping", {})
        return
    }

    // переподключение
    if (websocket) {
        try { websocket.close() } catch (error) { }
    }
    websocket = open_websocket()
    reconnect_attempts = reconnect_attempts + 1
}

setInterval(check_connection_and_update, PING_INTERVAL_MS)

export function get_websocket() {
    return websocket
}

export function get_http_address() {
    return path2server_http
}

export let current_mark_id = null
let pending_control_key = null
let has_pending_control = false

// актуальный id контролируемой сущности: локальный current_mark_id
// (ставится командой take_control) с фолбэком на серверный observer_id
export function get_current_mark_id() {
    return current_mark_id || get_observer_id()
}

// отправляет отложенную команду take_control (включая "выпуск" c null), если сокет готов
function flush_pending_control() {
    if (!has_pending_control) return
    if (!websocket || websocket.readyState !== 1) return
    websocket.send(JSON.stringify({
        "level": "connection",
        "target_id": pending_control_key,
        "action": "take_control_on_entity",
        "params": { "target_id": pending_control_key }
    }))
}

export function send_command(level, target_id, command, params, null_confirmed = false) {
    // запоминаем контролируемую сущность ДО проверки готовности сокета,
    // чтобы текущий mark_id был доступен даже при ещё не открытом WebSocket
    if (command === "take_control_on_entity") current_mark_id = target_id
    if (!websocket || websocket.readyState !== 1) return
    if (!null_confirmed) if (!target_id) if (command !== "take_control_on_entity") return

    let res = {
        "level": level,
        "target_id": target_id,
        "action": command,
        "params": params
    }

    websocket.send(JSON.stringify(res));
}

export function get_system_state(system_name) {
    let message_data_json = input_message_last_json
    if (typeof (message_data_json) != typeof ({})) return null
    if (!("state_data" in message_data_json)) return null
    if (!message_data_json['state_data']) return null
    if (!(system_name in message_data_json['state_data'])) return null
    return message_data_json['state_data'][system_name]
}

export function get_navdata() {
    try {
        let message_data_json = input_message_last_json
        if (typeof (message_data_json) != typeof ({})) return null
        if (!("nav_data" in message_data_json)) return null
        if (!("hBodies" in message_data_json['nav_data'])) return null
        if (!("lBodies" in message_data_json['nav_data'])) return null
        return message_data_json['nav_data']
    } catch (error) {
        return null
    }
}

export function get_performance() {
    let message_data_json = input_message_last_json
    if (typeof (message_data_json) != typeof ({})) return null
    if (!("performance" in message_data_json)) return null
    return message_data_json['performance']
}

export function get_server_systems_state() {
    let message_data_json = input_message_last_json
    if (typeof (message_data_json) != typeof ({})) return null
    if (!("systems_state" in message_data_json)) return null

    return message_data_json['systems_state']
}

export function get_ships_state() {
    let message_data_json = input_message_last_json
    if (typeof (message_data_json) != typeof ({})) return null
    if (!("ships_state" in message_data_json)) return null
    return message_data_json['ships_state']
}

export function get_stations_state() {
    let message_data_json = input_message_last_json
    if (typeof (message_data_json) != typeof ({})) return null
    if (!("stations_state" in message_data_json)) return null
    return message_data_json['stations_state']
}

export function get_observer_id() {
    let message_data_json = input_message_last_json
    if (typeof (message_data_json) != typeof ({})) return null
    if (!("observer_id" in message_data_json)) return null
    return message_data_json['observer_id']
}

export function get_capmarks() {
    let message_data_json = input_message_last_json
    if (typeof (message_data_json) != typeof ({})) return null
    if (!("cap_marks" in message_data_json)) return null
    return message_data_json['cap_marks']
}

export function get_solarflare() {
    let message_data_json = input_message_last_json
    if (typeof (message_data_json) != typeof ({})) return null
    if (!("solar_flare" in message_data_json)) return null
    return message_data_json['solar_flare']
}

export function get_medicine_state(username) {
    let message_data_json = get_system_state("med_sm")
    if (!message_data_json) return true
    if (!("roles" in message_data_json)) return true
    let role = message_data_json["roles"][username]
    if (!role) return true
    return !role["disabled"]
}

export function take_control(key) {
    // выставляем mark_id синхронно и запоминаем отложенную команду,
    // чтобы она ушла, как только WebSocket станет готов
    current_mark_id = key
    pending_control_key = key
    has_pending_control = true
    flush_pending_control()
}

export function is_taking_damage() {
    let message_data_json = get_system_state("damage_sm")
    if (!message_data_json) return false
    return message_data_json["is_taking_damage"]
}

export function get_map_border() {
    let message_data_json = input_message_last_json
    if (typeof (message_data_json) != typeof ({})) return null
    if (!("map_border" in message_data_json)) return null
    return message_data_json['map_border']
}
