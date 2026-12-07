# Política de privacidad — Asistente ThermoDrive HTM-240 (ARSOFT)

Última actualización: 07/12/2026. Es el mismo texto que muestra la aplicación en `/privacidad` (`frontend/src/pages/PrivacyPage.tsx`); si se cambia uno, hay que cambiar el otro.

## 1. Quién trata los datos

El asistente es un prototipo académico desarrollado por ARSOFT para consultar la documentación técnica del ThermoDrive HTM-240. Los datos los gestiona el equipo del proyecto en el servidor donde está instalada la aplicación. Para cualquier consulta sobre tus datos, dirígete al administrador de la aplicación.

## 2. Qué datos se guardan

- **Cuenta:** nombre de usuario, contraseña cifrada (nunca la contraseña en claro), rol, si la cuenta está activa y fecha de alta.
- **Sesión:** una huella cifrada del código de sesión en el servidor y el propio código en el almacenamiento local de tu navegador, para no pedirte la contraseña en cada visita.
- **Conversaciones:** título, preguntas, respuestas con sus referencias, versión del equipo y tipo de usuario elegidos, favoritos y fechas.
- **Registro técnico de consultas:** por cada pregunta, tu identificador numérico de usuario, el texto de la pregunta, los documentos consultados, el resultado, las alertas de seguridad y el tiempo de respuesta. No guarda la respuesta completa, ni contraseñas, ni códigos de sesión.

## 3. Para qué se usan

- Identificarte y mantener tu historial separado del de los demás usuarios.
- Responder a tus preguntas con la documentación técnica.
- Detectar errores y medir la calidad y el tiempo de las respuestas (registro técnico).

## 4. Con quién se comparten

Para generar la respuesta, tu pregunta, los mensajes anteriores de esa misma conversación y los fragmentos de la documentación que se han encontrado se envían al servicio de inteligencia artificial Groq. No se envían tu nombre de usuario ni tu contraseña.

No escribas en las preguntas datos personales ni información confidencial: no son necesarios para el diagnóstico técnico.

Los datos no se venden ni se ceden a nadie más.

## 5. Quién puede verlos

- Solo tú puedes ver tus conversaciones: el servidor rechaza el acceso de cualquier otro usuario.
- El administrador ve la lista de cuentas (usuario, rol, estado y fecha de alta) y puede activarlas o desactivarlas, pero no puede leer tus conversaciones desde la aplicación.
- El registro técnico solo lo consulta el equipo del proyecto para analizar errores y calidad.

## 6. Cuánto tiempo se conservan

- Las conversaciones, hasta que las borres.
- La cuenta, mientras exista el prototipo. Una cuenta desactivada conserva sus conversaciones hasta que se pida su eliminación.
- El registro técnico de consultas se elimina al terminar el proyecto. Al ser un prototipo, este borrado no es automático: lo hace el equipo.

## 7. Seguridad

- Las contraseñas se guardan cifradas (PBKDF2-SHA256 con sal) y nunca se pueden recuperar.
- Solo puede haber una sesión abierta por cuenta: al entrar en otro navegador se cierra la anterior.
- **Limitación del prototipo:** la sesión no caduca sola. En un ordenador compartido, pulsa siempre «Cerrar sesión» al terminar.

## 8. Tus derechos

Puedes:

- Borrar tus conversaciones en cualquier momento desde el historial.
- Pedir al administrador una copia de tus datos, su corrección o la eliminación de tu cuenta y de todo lo asociado a ella, incluidas tus líneas del registro técnico.

Estos derechos son los que reconoce el Reglamento General de Protección de Datos (RGPD). Si consideras que no se han respetado, puedes reclamar ante la Agencia Española de Protección de Datos.

---

## Notas para el equipo (no se muestran en la aplicación)

| Compromiso de la política | Cómo se cumple hoy | Pendiente |
|---|---|---|
| Aislamiento de conversaciones | Comprobado: pruebas de backend, E2E-22 a E2E-25 y Playwright | — |
| El administrador no lee conversaciones | No existe ningún endpoint de administración que las devuelva (`backend/routers/admin.py`) | — |
| Borrado del registro técnico al final del proyecto | Manual: vaciar `backend/logs/consultas.jsonl` (volumen `app_logs` en Docker) | Hacerlo al cerrar el proyecto |
| Eliminar una cuenta a petición | Manual en la base de datos (`users`, que borra en cascada sus conversaciones) y sus líneas del registro por `user_id` | No hay botón en la aplicación |
| Sesión sin caducidad | Documentada como limitación del prototipo | Decisión formal en la tarea 3-33 |
