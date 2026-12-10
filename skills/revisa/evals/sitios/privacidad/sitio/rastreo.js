// Pone una cookie de analítica y carga un "píxel" de otro host, sin esperar al consentimiento
document.cookie = "_ga=GA1.1.123.456; path=/";
var i = new Image(); i.src = location.protocol + "//localhost:" + location.port + "/pixel.gif";
