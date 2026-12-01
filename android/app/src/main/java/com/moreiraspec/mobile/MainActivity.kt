package com.moreiraspec.mobile

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CameraAlt
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import com.moreiraspec.mobile.data.InventoryDbHelper
import com.moreiraspec.mobile.export.ZipExporter
import com.moreiraspec.mobile.model.Ms2Decoder
import com.moreiraspec.mobile.model.ScannedMachine
import com.moreiraspec.mobile.ui.QrScannerScreen
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

private val BgNavy = Color(0xFF0F172A)
private val CardSlate = Color(0xFF1E293B)
private val BorderSlate = Color(0xFF334155)
private val CyanPrimary = Color(0xFF38BDF8)
private val PurpleAction = Color(0xFF8B5CF6)
private val GreenSuccess = Color(0xFF10B981)
private val TextLight = Color(0xFFF8FAFC)
private val TextMuted = Color(0xFF94A3B8)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(0xFF0F172A.toInt()),
            navigationBarStyle = SystemBarStyle.dark(0xFF1E293B.toInt()),
        )
        super.onCreate(savedInstanceState)
        val db = InventoryDbHelper(this)
        setContent {
            MaterialTheme(
                colorScheme = darkColorScheme(
                    primary = CyanPrimary,
                    secondary = PurpleAction,
                    background = BgNavy,
                    surface = CardSlate,
                    onBackground = TextLight,
                    onSurface = TextLight,
                )
            ) {
                MoreiraMobileApp(db)
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MoreiraMobileApp(db: InventoryDbHelper) {
    val context = LocalContext.current
    var machines by remember { mutableStateOf(db.getAllMachines()) }
    var isScanning by remember { mutableStateOf(false) }
    var pendingMachine by remember { mutableStateOf<ScannedMachine?>(null) }
    var showClearConfirm by remember { mutableStateOf(false) }

    val cameraPermissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            isScanning = true
        } else {
            Toast.makeText(context, "Permissão de câmera necessária para ler QR Code e tirar fotos.", Toast.LENGTH_LONG).show()
        }
    }

    if (isScanning) {
        QrScannerScreen(
            onQrDetected = { raw ->
                isScanning = false
                try {
                    val now = SimpleDateFormat("dd/MM/yyyy HH:mm:ss", Locale.getDefault()).format(Date())
                    val decoded = Ms2Decoder.decode(raw, now)
                    pendingMachine = decoded.copy(cliente = db.getLastClient())
                } catch (e: Exception) {
                    Toast.makeText(context, e.message ?: "Erro ao ler QR Code.", Toast.LENGTH_LONG).show()
                }
            },
            onBack = { isScanning = false },
        )
        return
    }

    Scaffold(
        containerColor = BgNavy,
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        topBar = {
            Surface(color = CardSlate) {
                TopAppBar(
                    modifier = Modifier.statusBarsPadding(),
                    title = {
                        Column {
                            Text("MOREIRA SPEC", color = CyanPrimary, fontWeight = FontWeight.Bold, fontSize = 18.sp)
                            Text("Coletor de Inventário (${machines.size} máquina(s))", color = TextMuted, fontSize = 12.sp)
                        }
                    },
                    colors = TopAppBarDefaults.topAppBarColors(containerColor = CardSlate),
                    actions = {
                        if (machines.isNotEmpty()) {
                            TextButton(onClick = { showClearConfirm = true }) {
                                Text("Limpar", color = Color(0xFFEF4444), fontWeight = FontWeight.Bold)
                            }
                        }
                    }
                )
            }
        },
        bottomBar = {
            Surface(color = CardSlate, tonalElevation = 4.dp) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .navigationBarsPadding()
                        .padding(horizontal = 14.dp, vertical = 12.dp)
                ) {
                    Button(
                        onClick = {
                            val hasPerm = ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) ==
                                PackageManager.PERMISSION_GRANTED
                            if (hasPerm) isScanning = true else cameraPermissionLauncher.launch(Manifest.permission.CAMERA)
                        },
                        modifier = Modifier.fillMaxWidth().height(50.dp),
                        shape = RoundedCornerShape(12.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = PurpleAction),
                    ) {
                        Icon(Icons.Default.QrCodeScanner, contentDescription = null)
                        Spacer(Modifier.width(8.dp))
                        Text("Ler Máquina (QR Code)", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                    }

                    if (machines.isNotEmpty()) {
                        Spacer(Modifier.height(10.dp))
                        Button(
                            onClick = {
                                runCatching {
                                    val zipFile = ZipExporter.exportToZip(context, machines)
                                    val uri: Uri = FileProvider.getUriForFile(
                                        context,
                                        "${context.packageName}.fileprovider",
                                        zipFile
                                    )
                                    val share = Intent(Intent.ACTION_SEND).apply {
                                        type = "application/zip"
                                        putExtra(Intent.EXTRA_STREAM, uri)
                                        putExtra(Intent.EXTRA_SUBJECT, "Inventário Moreira Spec (${machines.size} máquinas)")
                                        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                    }
                                    context.startActivity(Intent.createChooser(share, "Exportar Inventário (.ZIP)"))
                                }.onFailure { err ->
                                    Toast.makeText(context, "Erro ao exportar: ${err.message}", Toast.LENGTH_LONG).show()
                                }
                            },
                            modifier = Modifier.fillMaxWidth().height(48.dp),
                            shape = RoundedCornerShape(12.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = GreenSuccess),
                        ) {
                            Icon(Icons.Default.Share, contentDescription = null)
                            Spacer(Modifier.width(8.dp))
                            Text("Finalizar e Exportar (${machines.size} PCs)", fontWeight = FontWeight.Bold, fontSize = 14.sp)
                        }
                    }
                }
            }
        }
    ) { padding ->
        if (machines.isEmpty()) {
            Box(
                modifier = Modifier.fillMaxSize().padding(padding).padding(28.dp),
                contentAlignment = Alignment.Center,
            ) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Icon(Icons.Default.QrCodeScanner, contentDescription = null, tint = CyanPrimary, modifier = Modifier.size(64.dp))
                    Spacer(Modifier.height(14.dp))
                    Text("Nenhuma máquina lida ainda", fontWeight = FontWeight.Bold, fontSize = 18.sp, color = TextLight)
                    Spacer(Modifier.height(6.dp))
                    Text(
                        "Abra o Moreira Spec no PC, clique em 'Ler Máquina (QR Code)' abaixo, informe apenas Cliente e Setor (e foto opcional) e ao final clique em Finalizar.",
                        color = TextMuted,
                        fontSize = 13.sp,
                    )
                }
            }
        } else {
            LazyColumn(
                modifier = Modifier.fillMaxSize().padding(padding).padding(horizontal = 14.dp, vertical = 10.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                items(machines, key = { it.id }) { m ->
                    MachineListCard(
                        machine = m,
                        onDelete = {
                            db.deleteMachine(m)
                            machines = db.getAllMachines()
                        }
                    )
                }
            }
        }
    }

    pendingMachine?.let { scanned ->
        ConfirmScannedDialog(
            machine = scanned,
            onDismiss = { pendingMachine = null },
            onSave = { finalMachine ->
                db.saveLastClient(finalMachine.cliente)
                db.insertMachine(finalMachine)
                machines = db.getAllMachines()
                pendingMachine = null
                Toast.makeText(context, "${finalMachine.hostname} salvo no inventário!", Toast.LENGTH_SHORT).show()
            }
        )
    }

    if (showClearConfirm) {
        AlertDialog(
            onDismissRequest = { showClearConfirm = false },
            containerColor = CardSlate,
            title = { Text("Limpar lista de coleta?", color = TextLight) },
            text = { Text("Isso removerá todas as ${machines.size} máquinas lidas e suas fotos temporárias deste aparelho.", color = TextMuted) },
            confirmButton = {
                TextButton(
                    onClick = {
                        db.clearAll()
                        machines = emptyList()
                        showClearConfirm = false
                    }
                ) { Text("Limpar Tudo", color = Color(0xFFEF4444), fontWeight = FontWeight.Bold) }
            },
            dismissButton = {
                TextButton(onClick = { showClearConfirm = false }) { Text("Cancelar", color = TextMuted) }
            }
        )
    }
}

@Composable
private fun MachineListCard(machine: ScannedMachine, onDelete: () -> Unit) {
    var expanded by remember { mutableStateOf(false) }

    Card(
        colors = CardDefaults.cardColors(containerColor = CardSlate),
        shape = RoundedCornerShape(12.dp),
        modifier = Modifier
            .fillMaxWidth()
            .border(1.dp, BorderSlate, RoundedCornerShape(12.dp))
            .clickable { expanded = !expanded },
    ) {
        Column(modifier = Modifier.fillMaxWidth().padding(14.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                val fotoBitmap = remember(machine.fotoPath) {
                    machine.fotoPath?.let { path ->
                        val f = File(path)
                        if (f.isFile) BitmapFactory.decodeFile(f.absolutePath) else null
                    }
                }
                if (fotoBitmap != null) {
                    Image(
                        bitmap = fotoBitmap.asImageBitmap(),
                        contentDescription = machine.hostname,
                        contentScale = ContentScale.Crop,
                        modifier = Modifier.size(58.dp).clip(RoundedCornerShape(8.dp)),
                    )
                    Spacer(Modifier.width(12.dp))
                }

                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        "${machine.hostname} (${machine.tipoEquipamento})",
                        color = CyanPrimary,
                        fontWeight = FontWeight.Bold,
                        fontSize = 15.sp,
                    )
                    Text(
                        "Cliente: ${machine.cliente.ifEmpty { "-" }}  •  Setor: ${machine.setor.ifEmpty { "-" }}",
                        color = TextLight,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.SemiBold,
                    )
                    Text(
                        "${machine.cpu} • ${machine.ramTotal}",
                        color = TextMuted,
                        fontSize = 11.sp,
                        maxLines = 2,
                    )
                    if (machine.ehWin10 || machine.precisaReiniciar) {
                        Spacer(Modifier.height(4.dp))
                        val alertMsg = buildList {
                            if (machine.ehWin10) add("Win 10 Sem Suporte")
                            if (machine.precisaReiniciar) add("Reiniciar")
                        }.joinToString(" • ")
                        Text(alertMsg, color = Color(0xFFF59E0B), fontSize = 11.sp, fontWeight = FontWeight.Bold)
                    }
                }

                Icon(
                    imageVector = if (expanded) Icons.Default.KeyboardArrowUp else Icons.Default.KeyboardArrowDown,
                    contentDescription = "Detalhes",
                    tint = CyanPrimary,
                )
                IconButton(onClick = onDelete) {
                    Icon(Icons.Default.Delete, contentDescription = "Remover", tint = TextMuted)
                }
            }

            if (expanded) {
                Spacer(Modifier.height(8.dp))
                HorizontalDivider(color = BorderSlate)
                Spacer(Modifier.height(8.dp))
                DetailLine("Equipamento", "${machine.modeloEquipamento} (Serial: ${machine.serviceTag})")
                DetailLine("Usuário", machine.usuario)
                DetailLine("Placa-Mãe", machine.placaMae)
                DetailLine("BIOS", machine.bios)
                DetailLine("CPU / Geração", "${machine.geracaoCpu} • ${machine.nucleosFreq}")
                DetailLine("Temp. CPU / Win 11", "${machine.temperaturaCpu} • Win 11: ${machine.compativelWin11}")
                DetailLine("RAM / Slots", "${machine.ramTotal} (${machine.ramPerfil})")
                DetailLine("Módulos RAM", machine.ramModulos)
                DetailLine("GPU", machine.gpu)
                DetailLine("Discos", machine.discos)
                DetailLine("Partições", machine.particoes)
                DetailLine("Sistema", "${machine.sistemaOperacional} (${machine.buildSo})")
                DetailLine("Bateria", machine.bateria)
                DetailLine("Uptime / Coleta", "${machine.uptime} • Lido: ${machine.lidoEmCelular}")
                if (machine.sugestoes.isNotEmpty()) {
                    DetailLine("Sugestões", machine.sugestoes.joinToString(" | "))
                }
            }
        }
    }
}

@Composable
private fun DetailLine(label: String, value: String) {
    Row(modifier = Modifier.fillMaxWidth().padding(vertical = 2.dp)) {
        Text("$label: ", color = CyanPrimary, fontSize = 11.sp, fontWeight = FontWeight.Bold)
        Text(value, color = TextLight, fontSize = 11.sp)
    }
}

@Composable
private fun ConfirmScannedDialog(
    machine: ScannedMachine,
    onDismiss: () -> Unit,
    onSave: (ScannedMachine) -> Unit,
) {
    val context = LocalContext.current
    var cliente by remember { mutableStateOf(machine.cliente) }
    var setor by remember { mutableStateOf(machine.setor) }
    var savedPhotoPath by remember { mutableStateOf<String?>(null) }
    var tempCaptureFile by remember { mutableStateOf<File?>(null) }

    val takePictureLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.TakePicture()
    ) { success ->
        val raw = tempCaptureFile
        if (success && raw != null && raw.isFile) {
            runCatching {
                val compressed = ZipExporter.compressAndSavePhoto(context, raw, cliente, machine.hostname)
                savedPhotoPath = compressed.absolutePath
            }.onFailure {
                Toast.makeText(context, "Falha ao salvar foto: ${it.message}", Toast.LENGTH_SHORT).show()
            }
        }
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = CardSlate,
        title = {
            Text("${machine.hostname} (${machine.tipoEquipamento})", color = CyanPrimary, fontWeight = FontWeight.Bold)
        },
        text = {
            Column(modifier = Modifier.verticalScroll(rememberScrollState())) {
                DetailLine("Modelo / Serial", "${machine.modeloEquipamento} • SN: ${machine.serviceTag}")
                DetailLine("Usuário", machine.usuario)
                DetailLine("Placa-Mãe", machine.placaMae)
                DetailLine("BIOS", machine.bios)
                DetailLine("CPU", "${machine.cpu} (${machine.geracaoCpu} | ${machine.nucleosFreq})")
                DetailLine("Temp / Win 11", "${machine.temperaturaCpu} • Win 11: ${machine.compativelWin11}")
                DetailLine("RAM / Slots", "${machine.ramTotal} (${machine.ramPerfil})")
                DetailLine("Módulos RAM", machine.ramModulos)
                DetailLine("GPU", machine.gpu)
                DetailLine("Discos", machine.discos)
                DetailLine("Partições", machine.particoes)
                DetailLine("SO / Build", "${machine.sistemaOperacional} (${machine.buildSo})")
                DetailLine("Bateria", machine.bateria)
                DetailLine("Uptime", machine.uptime)

                Spacer(Modifier.height(12.dp))
                OutlinedTextField(
                    value = cliente,
                    onValueChange = { cliente = it },
                    label = { Text("Cliente / Empresa") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = CyanPrimary,
                        unfocusedBorderColor = BorderSlate,
                        focusedTextColor = TextLight,
                        unfocusedTextColor = TextLight,
                    )
                )
                Spacer(Modifier.height(8.dp))
                OutlinedTextField(
                    value = setor,
                    onValueChange = { setor = it },
                    label = { Text("Setor / Local") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = CyanPrimary,
                        unfocusedBorderColor = BorderSlate,
                        focusedTextColor = TextLight,
                        unfocusedTextColor = TextLight,
                    )
                )

                Spacer(Modifier.height(12.dp))
                OutlinedButton(
                    onClick = {
                        val tmpDir = File(context.cacheDir, "camera_tmp").apply { mkdirs() }
                        val tmpFile = File(tmpDir, "cap_${System.currentTimeMillis()}.jpg")
                        tempCaptureFile = tmpFile
                        val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", tmpFile)
                        takePictureLauncher.launch(uri)
                    },
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(10.dp),
                ) {
                    Icon(Icons.Default.CameraAlt, contentDescription = null, tint = CyanPrimary)
                    Spacer(Modifier.width(8.dp))
                    Text(
                        if (savedPhotoPath == null) "Tirar Foto da Máquina (Opcional)" else "Foto Anexada ✓ (Refazer)",
                        color = CyanPrimary,
                        fontWeight = FontWeight.Bold,
                    )
                }
            }
        },
        confirmButton = {
            Button(
                onClick = {
                    onSave(
                        machine.copy(
                            cliente = cliente.trim(),
                            setor = setor.trim(),
                            fotoPath = savedPhotoPath,
                        )
                    )
                },
                colors = ButtonDefaults.buttonColors(containerColor = GreenSuccess),
            ) {
                Text("Salvar Máquina", fontWeight = FontWeight.Bold)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Cancelar", color = TextMuted) }
        }
    )
}
