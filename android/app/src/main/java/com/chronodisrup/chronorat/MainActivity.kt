package com.chronodisrup.chronorat

import android.os.BatteryManager
import android.os.Build
import android.os.Bundle
import android.content.Context
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.OutlinedTextField
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences("chrono_device", Context.MODE_PRIVATE)
        setContent {
            var label by remember { mutableStateOf(Build.MODEL.take(60)) }
            var enrollmentCode by remember { mutableStateOf("") }
            var serverUrl by remember { mutableStateOf(prefs.getString("server_url", BuildConfig.API_BASE_URL) ?: BuildConfig.API_BASE_URL) }
            var enrolled by remember { mutableStateOf(prefs.getString("token", null) != null) }
            var message by remember { mutableStateOf("Not enrolled. Enrollment requires your action.") }
            var busy by remember { mutableStateOf(false) }
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    Column(
                        modifier = Modifier.fillMaxSize().padding(24.dp),
                        verticalArrangement = Arrangement.spacedBy(16.dp)
                    ) {
                        Text("CHRONO RAT", style = MaterialTheme.typography.headlineMedium)
                        Text("Consent-based device administration")
                        OutlinedTextField(
                            value = serverUrl,
                            onValueChange = { serverUrl = it },
                            label = { Text("HTTPS server URL") },
                            modifier = Modifier.fillMaxWidth()
                        )
                        OutlinedTextField(
                            value = enrollmentCode,
                            onValueChange = { enrollmentCode = it },
                            label = { Text("Enrollment code") },
                            modifier = Modifier.fillMaxWidth()
                        )
                        OutlinedTextField(
                            value = label,
                            onValueChange = { label = it },
                            label = { Text("Device label") },
                            modifier = Modifier.fillMaxWidth()
                        )
                        Text("This app sends only the device label, model, and battery percentage after you enroll.")
                        Button(
                            enabled = !busy && !enrolled && enrollmentCode.isNotBlank(),
                            onClick = {
                                busy = true
                                prefs.edit().putString("server_url", serverUrl.trimEnd('/')).apply()
                                message = "Contacting server…"
                                Thread {
                                    val result = runCatching {
                                        val response = request(
                                            "/api/v1/devices/enroll",
                                            JSONObject().put("enrollment_code", enrollmentCode).put("label", label).put("model", Build.MODEL),
                                            null
                                        )
                                        prefs.edit()
                                            .putString("device_id", response.getString("device_id"))
                                            .putString("token", response.getString("device_token"))
                                            .putString("server_url", serverUrl.trimEnd('/'))
                                            .apply()
                                        "Enrolled. Device ID: " + response.getString("device_id")
                                    }.getOrElse { "Enrollment failed: " + it.message }
                                    runOnUiThread { message = result; busy = false; if (result.startsWith("Enrolled.")) enrolled = true }
                                }.start()
                            },
                            modifier = Modifier.fillMaxWidth()
                        ) { Text(if (busy) "Please wait…" else "Enroll this device") }

                        Button(
                            enabled = !busy && enrolled,
                            onClick = {
                                busy = true
                                Thread {
                                    val result = runCatching {
                                        val manager = getSystemService(BATTERY_SERVICE) as BatteryManager
                                        val battery = manager.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
                                            .coerceIn(0, 100)
                                        request(
                                            "/api/v1/devices/heartbeat",
                                            JSONObject().put("battery_percent", battery),
                                            prefs.getString("token", null)
                                        )
                                        "Check-in successful. Battery: $battery%"
                                    }.getOrElse { "Check-in failed: " + it.message }
                                    runOnUiThread { message = result; busy = false }
                                }.start()
                            },
                            modifier = Modifier.fillMaxWidth()
                        ) { Text("Send health check-in") }
                        Text(message)
                        if (prefs.getString("token", null) != null) {
                            Button(onClick = {
                                prefs.edit().remove("token").remove("device_id").apply()
                                enrolled = false
                                message = "Disconnected on this device. Ask the administrator to revoke its server record."
                            }, modifier = Modifier.fillMaxWidth()) { Text("Disconnect this device") }
                        }
                        Text("You can stop using this app or uninstall it at any time. An administrator can revoke this device.")
                    }
                }
            }
        }
    }

    private fun request(path: String, body: JSONObject, token: String?): JSONObject {
        val base = getSharedPreferences("chrono_device", Context.MODE_PRIVATE)
            .getString("server_url", BuildConfig.API_BASE_URL)!!.trimEnd('/')
        require(base.startsWith("https://")) { "Configure an HTTPS server URL before enrollment." }
        val connection = (URL(base + path).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 10000
            readTimeout = 10000
            doOutput = true
            setRequestProperty("Content-Type", "application/json")
            if (token != null) setRequestProperty("X-Chrono-Device-Token", token)
        }
        return try {
            connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            val stream = if (connection.responseCode in 200..299) connection.inputStream else connection.errorStream
            val text = stream.bufferedReader().use { it.readText() }
            if (connection.responseCode !in 200..299) error("HTTP ${connection.responseCode}: $text")
            JSONObject(text)
        } finally {
            connection.disconnect()
        }
    }
}
