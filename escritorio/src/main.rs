//! Ventana e icono de Popepo-Bet. Lanza `apuestas escritorio` (Python), que hace todo lo demás, y se entiende con él
//! así: lee de su salida `LISTO <url>` o `ERROR <mensaje>`, y para cerrarlo le cierra la entrada estándar.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::{
    fs::{self, File},
    io::{BufRead, BufReader},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{
        Mutex,
        atomic::{AtomicBool, Ordering},
    },
    thread,
    time::{Duration, Instant},
};

use tauri::{
    AppHandle, Manager, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent,
    menu::{Menu, MenuItem},
    tray::TrayIconBuilder,
    webview::NewWindowResponse,
};

const SALIR: &str = "--salir";
const ESPERA_AL_SALIR: Duration = Duration::from_secs(20);

struct Servidor {
    proceso: Mutex<Option<Child>>,
    saliendo: AtomicBool,
    datos: PathBuf,
}

fn main() {
    tauri::Builder::default()
        // El primero: abrir la app otra vez enseña la ventana que ya existe, y `popepo-bet --salir` la cierra
        .plugin(tauri_plugin_single_instance::init(|app, args, _| {
            if args.iter().any(|a| a == SALIR) {
                salir(app)
            } else {
                mostrar(app)
            }
        }))
        .setup(|app| {
            if std::env::args().any(|a| a == SALIR) {
                std::process::exit(0); // no había ninguna abierta
            }
            let datos = app.path().app_data_dir()?;
            fs::create_dir_all(datos.join("var/logs"))?;
            app.manage(Servidor {
                proceso: Mutex::new(None),
                saliendo: AtomicBool::new(false),
                datos,
            });
            crear_icono(app.handle())?;
            crear_ventana(app.handle())?;
            if let Err(e) = arrancar(app.handle()) {
                eprintln!("No se pudo lanzar Python: {e}");
                fallo(
                    app.handle(),
                    "Falta una parte de Popepo-Bet. Vuelve a instalarlo.",
                );
            }
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("no se pudo abrir la ventana");
}

fn ventana(app: &AppHandle) -> Option<WebviewWindow> {
    app.get_webview_window("main")
}

fn mostrar(app: &AppHandle) {
    if let Some(v) = ventana(app) {
        let _ = v.show();
        let _ = v.unminimize();
        let _ = v.set_focus();
    }
}

fn crear_icono(app: &AppHandle) -> tauri::Result<()> {
    let abrir = MenuItem::with_id(app, "abrir", "Abrir Popepo-Bet", true, None::<&str>)?;
    let salir_ = MenuItem::with_id(app, "salir", "Salir", true, None::<&str>)?;
    let mut icono = TrayIconBuilder::with_id("popepo-bet")
        .tooltip("Popepo-Bet")
        .menu(&Menu::with_items(app, &[&abrir, &salir_])?)
        .on_menu_event(|app, evento| match evento.id.as_ref() {
            "abrir" => mostrar(app),
            "salir" => salir(app),
            _ => {}
        });
    if let Some(imagen) = app.default_window_icon() {
        icono = icono.icon(imagen.clone());
    }
    icono.build(app)?;
    Ok(())
}

fn crear_ventana(app: &AppHandle) -> tauri::Result<()> {
    let (navega, nueva) = (app.clone(), app.clone());
    let v = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
        .title("Popepo-Bet")
        .inner_size(1280.0, 860.0)
        .min_inner_size(380.0, 480.0)
        .on_navigation(move |url| es_nuestra(&navega, url))
        // Los enlaces que piden otra ventana (target="_blank") van al navegador del sistema
        .on_new_window(move |url, _| {
            es_nuestra(&nueva, &url);
            NewWindowResponse::Deny
        })
        .build()?;
    let app = app.clone();
    v.on_window_event(move |evento| {
        if let WindowEvent::CloseRequested { api, .. } = evento {
            api.prevent_close();
            esconder(&app);
        }
    });
    Ok(())
}

/// Si la dirección se abre dentro de la ventana. Las demás webs van al navegador del sistema.
fn es_nuestra(app: &AppHandle, url: &Url) -> bool {
    match (url.scheme(), url.host_str()) {
        ("tauri" | "about" | "blob" | "data", _) | ("http", Some("127.0.0.1")) => true,
        // Botones de la pantalla de error: así no necesita permisos de Tauri
        ("popepo", Some("registros")) => {
            abrir_fuera(&app.state::<Servidor>().datos.join("var/logs"));
            false
        }
        ("popepo", Some("salir")) => {
            salir(app);
            false
        }
        ("http" | "https", _) => {
            abrir_fuera(Path::new(url.as_str()));
            false
        }
        _ => false,
    }
}

fn abrir_fuera(que: &Path) {
    if let Ok(mut hijo) = Command::new("xdg-open").arg(que).spawn() {
        thread::spawn(move || hijo.wait());
    }
}

fn esconder(app: &AppHandle) {
    if let Some(v) = ventana(app) {
        let _ = v.hide();
    }
    // La primera vez se explica: la ventana desaparece pero la app sigue
    let marca = app.state::<Servidor>().datos.join("aviso-segundo-plano");
    if !marca.exists() {
        let aviso = "Sigue abierto junto al reloj y descargando datos. Para cerrarlo del todo, haz clic en su icono y \
                     elige Salir.";
        let _ = Command::new("notify-send")
            .args([
                "--app-name=Popepo-Bet",
                "--icon=popepo-bet",
                "Popepo-Bet",
                aviso,
            ])
            .status();
        let _ = File::create(marca);
    }
}

fn arrancar(app: &AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    let servidor = app.state::<Servidor>();
    let carga = app.path().resource_dir()?.join("carga");
    let errores = File::create(servidor.datos.join("var/logs/arranque.log"))?;
    let mut proceso = Command::new("python3")
        .args(["-m", "apuestas.cli", "escritorio", "--datos"])
        .arg(&servidor.datos)
        .arg("--panel")
        .arg(carga.join("panel"))
        .env(
            "PYTHONPATH",
            std::env::join_paths([carga.join("app/src"), carga.join("libs")])?,
        )
        .env("PYTHONNOUSERSITE", "1") // solo las librerías del paquete, no las que el usuario instaló con pip
        .env_remove("PYTHONHOME")
        .current_dir(&servidor.datos)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(errores)
        .spawn()?;
    let salida = proceso.stdout.take().ok_or("sin salida")?;
    *servidor.proceso.lock().unwrap() = Some(proceso);
    let app = app.clone();
    thread::spawn(move || {
        let mut avisado = false;
        for linea in BufReader::new(salida).lines().map_while(Result::ok) {
            if let Some(url) = linea
                .strip_prefix("LISTO ")
                .and_then(|u| Url::parse(u).ok())
            {
                if let Some(v) = ventana(&app) {
                    let _ = v.navigate(url);
                }
            } else if let Some(mensaje) = linea.strip_prefix("ERROR ") {
                avisado = true;
                fallo(&app, mensaje);
            }
        }
        // La salida se cerró: Python terminó
        if !avisado && !app.state::<Servidor>().saliendo.load(Ordering::SeqCst) {
            fallo(
                &app,
                "Popepo-Bet se detuvo. Pulsa Salir y vuelve a abrirlo.",
            );
        }
    });
    Ok(())
}

/// Enseña el mensaje en la pantalla de inicio, que lo lee de su dirección.
fn fallo(app: &AppHandle, mensaje: &str) {
    if let (Some(v), Ok(mut url)) = (ventana(app), Url::parse("tauri://localhost/index.html")) {
        url.query_pairs_mut().append_pair("error", mensaje);
        let _ = v.navigate(url);
        mostrar(app);
    }
}

/// Termina todo: tareas, API y base de datos. En un hilo, para no congelar el menú mientras se espera.
fn salir(app: &AppHandle) {
    if app
        .state::<Servidor>()
        .saliendo
        .swap(true, Ordering::SeqCst)
    {
        return;
    }
    if let Some(v) = ventana(app) {
        let _ = v.hide();
    }
    let app = app.clone();
    thread::spawn(move || {
        let servidor = app.state::<Servidor>();
        let proceso = servidor.proceso.lock().unwrap().take();
        if let Some(mut proceso) = proceso {
            drop(proceso.stdin.take());
            let limite = Instant::now() + ESPERA_AL_SALIR;
            while matches!(proceso.try_wait(), Ok(None)) && Instant::now() < limite {
                thread::sleep(Duration::from_millis(100));
            }
            if matches!(proceso.try_wait(), Ok(None)) {
                let _ = proceso.kill();
                let _ = proceso.wait();
            }
            // Si Python se cerró bien, la base ya está detenida y esto no hace nada
            let _ = Command::new("pg_ctl")
                .arg("-D")
                .arg(servidor.datos.join("pgdata"))
                .args(["-m", "immediate", "stop"])
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .status();
        }
        app.exit(0);
    });
}
