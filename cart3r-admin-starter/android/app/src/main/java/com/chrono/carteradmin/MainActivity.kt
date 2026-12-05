package com.chrono.carteradmin

import android.os.Bundle
import android.os.Build
import android.content.Context
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

private const val BASE_URL = "https://YOUR-DOMAIN.example"
private val http = OkHttpClient.Builder()
    .connectTimeout(15, TimeUnit.SECONDS)
    .readTimeout(15, TimeUnit.SECONDS)
    .build()

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { MaterialTheme { AdminScreen(this) } }
    }
}

@Composable
private fun AdminScreen(context: Context) {
    val prefs = remember { context.getSharedPreferences("carter_admin", Context.MODE_PRIVATE) }
    var server by remember { mutableStateOf(prefs.getString("server", BASE_URL) ?: BASE_URL) }
    var code by remember { mutableStateOf("") }
    var deviceToken by remember { mutableStateOf(prefs.getString("token", "") ?: "") }
    var deviceId by remember { mutableStateOf(prefs.getString("device_id", "") ?: "") }
    var status by remember { mutableStateOf(if (deviceToken.isBlank()) "Not enrolled" else "Enrolled") }
    var busy by remember { mutableStateOf(false) }
    var battery by remember { mutableStateOf("Not reported") }
    val scope = rememberCoroutineScope()

    suspend fun request(path: String, token: String? = null, json: String? = null): String =
        withContext(Dispatchers.IO) {
            val builder = Request.Builder().url(server.trimEnd('/') + path)
            if (token != null) builder.header("Authorization", "Bearer $token")
            if (json != null) builder.post(json.toRequestBody("application/json".toMediaType()))
            val response = http.newCall(builder.build()).execute()
            val body = response.body?.string().orEmpty()
            if (!response.isSuccessful) error("HTTP ${response.code}: $body")
            body
        }

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("CART3R ANDROID ADMIN", style = MaterialTheme.typography.headlineSmall)
        Text("Transparent device management • user-controlled enrollment")
        OutlinedTextField(server, { server = it }, label = { Text("HTTPS server URL") }, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(code, { code = it }, label = { Text("Enrollment code") }, modifier = Modifier.fillMaxWidth())
        Button(enabled = !busy && deviceToken.isBlank(), onClick = {
            busy = true
            status = "Enrolling…"
            scope.launch {
                try {
                    val payload = JSONObject()
                        .put("enrollment_code", code)
                        .put("device_name", Build.DEVICE)
                        .put("model", "${Build.MANUFACTURER} ${Build.MODEL}")
                        .toString()
                    val result = JSONObject(request("/v1/enroll", json = payload))
                    deviceToken = result.getString("device_token")
                    deviceId = result.getString("device_id")
                    prefs.edit().putString("server", server).putString("token", deviceToken)
                        .putString("device_id", deviceId).apply()
                    status = "Enrolled — connected by explicit user action"
                } catch (e: Exception) { status = "Enrollment failed: ${e.message}" }
                busy = false
            }
        }, modifier = Modifier.fillMaxWidth()) { Text("Connect this device") }

        Text("Status: $status")
        if (deviceToken.isNotBlank()) {
            Button(enabled = !busy, onClick = {
                busy = true
                scope.launch {
                    try {
                        val bm = context.getSystemService(Context.BATTERY_SERVICE) as android.os.BatteryManager
                        val level = bm.getIntProperty(android.os.BatteryManager.BATTERY_PROPERTY_CAPACITY).coerceIn(0,100)
                        val charging = context.registerReceiver(null,
                            android.content.IntentFilter(android.content.Intent.ACTION_BATTERY_CHANGED))
                            ?.getIntExtra(android.os.BatteryManager.EXTRA_STATUS, -1)
                            ?.let { it == 2 || it == 5 } ?: false
                        val payload = JSONObject().put("battery_percent", level)
                            .put("charging", charging).put("android_version", Build.VERSION.RELEASE)
                            .put("app_version", "0.1.0").toString()
                        request("/v1/heartbeat", deviceToken, payload)
                        battery = "$level% • ${if (charging) "Charging" else "Not charging"}"
                        status = "Diagnostics sent successfully"
                    } catch (e: Exception) { status = "Update failed: ${e.message}" }
                    busy = false
                }
            }, modifier = Modifier.fillMaxWidth()) { Text("Send diagnostics now") }
            Text("Last local battery reading: $battery")
            Button(enabled = !busy, onClick = {
                prefs.edit().remove("token").remove("device_id").apply()
                deviceToken = ""; deviceId = ""; status = "Disconnected locally"
            }, modifier = Modifier.fillMaxWidth(), colors = ButtonDefaults.buttonColors(
                containerColor = MaterialTheme.colorScheme.error)) { Text("Disconnect this device") }
        }
        Text("This app does not run hidden services or collect data in the background. "
            + "Diagnostics are sent only when you press the button.")
    }
}
