package br.org.cesar.blueguide.feature.fingerprint.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import br.org.cesar.blueguide.R
import br.org.cesar.blueguide.core.dataset.FingerprintLabel
import br.org.cesar.blueguide.core.dataset.RouteWaypoint
import br.org.cesar.blueguide.core.ui.DecimalInput
import br.org.cesar.blueguide.feature.fingerprint.domain.FingerprintRecorder
import br.org.cesar.blueguide.feature.fingerprint.domain.FingerprintRecorderState
import br.org.cesar.blueguide.feature.fingerprint.domain.StoredRecording
import br.org.cesar.blueguide.feature.fingerprint.domain.UploadStatus

/**
 * Counterpart of the iOS app's `FingerprintCollectorView`: label the current spot, record
 * for a set duration, see what came of it. [state] is the [FingerprintRecorder]'s, which
 * `FingerprintViewModel` owns.
 */
@Composable
fun FingerprintCollectorScreen(
    state: FingerprintRecorderState,
    /** Each recording's upload to the API, by [StoredRecording.name]. */
    uploads: Map<String, UploadStatus>,
    modifier: Modifier = Modifier,
    onStartRecording: (FingerprintLabel, durationSeconds: Double) -> Unit,
    onCancelRecording: () -> Unit,
    onDeleteRecording: (StoredRecording) -> Unit,
    onRetryUpload: (StoredRecording) -> Unit,
    /** The route of a walk, as in the iOS app: planned before, marked while recording. */
    onAddWaypoint: (RouteWaypoint) -> Unit = {},
    onRemoveWaypoint: (Int) -> Unit = {},
    onMoveWaypoint: (from: Int, to: Int) -> Unit = { _, _ -> },
    onMarkWaypoint: () -> Unit = {},
    onUndoMark: () -> Unit = {},
    onFinishNow: () -> Unit = {}
) {
    var session by remember { mutableStateOf("") }
    var point by remember { mutableStateOf("") }
    var xText by remember { mutableStateOf("") }
    var yText by remember { mutableStateOf("") }
    var minutes by remember { mutableStateOf(1) }
    var waypointPoint by remember { mutableStateOf("") }
    var waypointX by remember { mutableStateOf("") }
    var waypointY by remember { mutableStateOf("") }
    val newWaypoint = RouteWaypoint.of(
        waypointPoint,
        DecimalInput.parse(waypointX) ?: Double.NaN,
        DecimalInput.parse(waypointY) ?: Double.NaN
    )

    // iOS stops scanning in the background and Android throttles it with the screen off, so the
    // screen stays on while recording, as in the iOS app.
    val view = LocalView.current
    DisposableEffect(state.isRecording) {
        view.keepScreenOn = state.isRecording
        onDispose { view.keepScreenOn = false }
    }
    val context = LocalContext.current

    val label = FingerprintLabel.of(session, point, DecimalInput.parse(xText) ?: Double.NaN, DecimalInput.parse(yText) ?: Double.NaN)

    LazyColumn(modifier = modifier.fillMaxWidth()) {
        item {
            Column(Modifier.padding(16.dp)) {
                OutlinedTextField(
                    value = session,
                    onValueChange = { session = it },
                    enabled = !state.isRecording,
                    label = { Text(stringResource(R.string.fingerprint_session)) },
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = point,
                    onValueChange = { point = it },
                    enabled = !state.isRecording,
                    label = { Text(stringResource(R.string.fingerprint_point)) },
                    modifier = Modifier.fillMaxWidth().padding(top = 8.dp)
                )
                Row(Modifier.padding(top = 8.dp)) {
                    OutlinedTextField(
                        value = xText,
                        onValueChange = { xText = it },
                        enabled = !state.isRecording,
                        label = { Text(stringResource(R.string.fingerprint_x)) },
                        modifier = Modifier.weight(1f)
                    )
                    Spacer(Modifier.width(8.dp))
                    OutlinedTextField(
                        value = yText,
                        onValueChange = { yText = it },
                        enabled = !state.isRecording,
                        label = { Text(stringResource(R.string.fingerprint_y)) },
                        modifier = Modifier.weight(1f)
                    )
                }
                Row(
                    Modifier.fillMaxWidth().padding(top = 8.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(stringResource(R.string.fingerprint_duration, minutes))
                    Row {
                        OutlinedButton(onClick = { if (minutes > 1) minutes-- }, enabled = !state.isRecording) {
                            Text("−")
                        }
                        Spacer(Modifier.width(8.dp))
                        OutlinedButton(onClick = { if (minutes < 60) minutes++ }, enabled = !state.isRecording) {
                            Text("+")
                        }
                    }
                }
            }
        }

        item {
            Text(
                stringResource(R.string.fingerprint_route_title),
                style = MaterialTheme.typography.titleSmall,
                modifier = Modifier.padding(horizontal = 16.dp)
            )
        }
        items(state.route.size) { index ->
            val waypoint = state.route[index]
            ListItem(
                headlineContent = {
                    Text("${index + 1}. ${waypoint.point}  (${DecimalInput.text(waypoint.x)}, ${DecimalInput.text(waypoint.y)})")
                },
                trailingContent = {
                    when {
                        index < state.marks.size -> Text(
                            stringResource(
                                if (index ==
                                    0
                                ) {
                                    R.string.fingerprint_route_state_left
                                } else {
                                    R.string.fingerprint_route_state_arrived
                                }
                            ),
                            color = MaterialTheme.colorScheme.primary
                        )
                        state.isRecording && index == state.marks.size -> Text(
                            stringResource(R.string.fingerprint_route_state_next),
                            color = MaterialTheme.colorScheme.tertiary
                        )
                        !state.isRecording -> Row {
                            TextButton(onClick = { onMoveWaypoint(index, index - 1) }, enabled = index > 0) { Text("↑") }
                            TextButton(onClick = {
                                onMoveWaypoint(index, index + 1)
                            }, enabled = index < state.route.lastIndex) { Text("↓") }
                            TextButton(onClick = { onRemoveWaypoint(index) }) { Text(stringResource(R.string.fingerprint_route_remove)) }
                        }
                    }
                }
            )
        }
        item {
            Column(Modifier.padding(horizontal = 16.dp)) {
                OutlinedTextField(
                    value = waypointPoint,
                    onValueChange = { waypointPoint = it },
                    label = { Text(stringResource(R.string.fingerprint_route_point)) },
                    modifier = Modifier.fillMaxWidth()
                )
                Row(Modifier.padding(top = 8.dp)) {
                    OutlinedTextField(value = waypointX, onValueChange = {
                        waypointX = it
                    }, label = { Text(stringResource(R.string.fingerprint_x)) }, modifier = Modifier.weight(1f))
                    Spacer(Modifier.width(8.dp))
                    OutlinedTextField(value = waypointY, onValueChange = {
                        waypointY = it
                    }, label = { Text(stringResource(R.string.fingerprint_y)) }, modifier = Modifier.weight(1f))
                }
                OutlinedButton(
                    onClick = {
                        val waypoint = newWaypoint ?: return@OutlinedButton
                        // The first waypoint also fills in where the recording is, when still empty: a
                        // walk's rows are labelled with where it starts.
                        if (state.route.isEmpty() && point.isEmpty() && xText.isEmpty() && yText.isEmpty()) {
                            point = waypoint.point
                            xText = DecimalInput.text(waypoint.x)
                            yText = DecimalInput.text(waypoint.y)
                        }
                        onAddWaypoint(waypoint)
                        waypointPoint = ""
                        waypointX = ""
                        waypointY = ""
                    },
                    enabled = newWaypoint != null,
                    modifier = Modifier.padding(top = 8.dp)
                ) { Text(stringResource(R.string.fingerprint_route_add)) }
                Text(
                    stringResource(R.string.fingerprint_route_help),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 8.dp, bottom = 16.dp)
                )
            }
        }

        item {
            Column(Modifier.padding(horizontal = 16.dp)) {
                val active = state.activeRecording
                if (active != null) {
                    Text(stringResource(R.string.fingerprint_recording, active.label.session, active.label.point, state.recordCount))
                    // Indeterminate: the recorder knows elapsed row counts, not a 0..1
                    // fraction of the planned duration, so this is "recording", not a timer.
                    LinearProgressIndicator(modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp))
                    if (state.route.isNotEmpty()) {
                        RouteMarkingControls(state, onMarkWaypoint, onUndoMark, onFinishNow)
                    }
                    OutlinedButton(onClick = onCancelRecording) {
                        Text(stringResource(R.string.fingerprint_cancel))
                    }
                } else {
                    Button(onClick = { label?.let { onStartRecording(it, minutes * 60.0) } }, enabled = label != null) {
                        Text(stringResource(R.string.fingerprint_start, minutes))
                    }
                }
                state.errorMessage?.let {
                    Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(top = 8.dp))
                }
            }
        }

        state.lastRecording?.let { last ->
            item { HorizontalDivider(Modifier.padding(vertical = 16.dp)) }
            item {
                Text(
                    stringResource(R.string.fingerprint_last_recording, last.label.session, last.label.point, last.durationSeconds.toInt()),
                    style = MaterialTheme.typography.titleSmall,
                    modifier = Modifier.padding(horizontal = 16.dp)
                )
            }
            if (last.recordsPerBeacon.isEmpty()) {
                item {
                    Text(
                        stringResource(R.string.fingerprint_last_recording_empty),
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(16.dp)
                    )
                }
            } else {
                items(last.recordsPerBeacon.keys.sortedBy { it.value }) { beacon ->
                    ListItem(
                        headlineContent = { Text(beacon.value) },
                        trailingContent = {
                            Text("${last.recordsPerBeacon[beacon] ?: 0} · %.1f/s".format(last.ratePerSecond(beacon)))
                        }
                    )
                }
            }
        }

        if (state.recordings.isNotEmpty()) {
            item { HorizontalDivider(Modifier.padding(vertical = 16.dp)) }
            item {
                Row(
                    Modifier.fillMaxWidth().padding(horizontal = 16.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(stringResource(R.string.fingerprint_recordings), style = MaterialTheme.typography.titleSmall)
                    TextButton(
                        onClick = { FingerprintSharing.share(context, StoredRecording.filesOf(state.recordings)) },
                        enabled = !state.isRecording
                    ) { Text(stringResource(R.string.fingerprint_export_all)) }
                }
            }
            items(state.recordings, key = { it.name }) { recording ->
                val upload = uploads[recording.name]
                ListItem(
                    headlineContent = { Text(recording.name) },
                    // A CSV without its JSON was cut before the time was up: leave it out of the dataset.
                    supportingContent = when {
                        !recording.isComplete -> {
                            { Text(stringResource(R.string.fingerprint_incomplete), color = MaterialTheme.colorScheme.error) }
                        }
                        recording.hasRoute -> {
                            { Text(stringResource(R.string.fingerprint_with_route), color = MaterialTheme.colorScheme.onSurfaceVariant) }
                        }
                        upload != null -> {
                            { UploadStatusText(upload) }
                        }
                        else -> null
                    },
                    trailingContent = {
                        Row {
                            if (upload is UploadStatus.Failed) {
                                TextButton(onClick = { onRetryUpload(recording) }) {
                                    Text(stringResource(R.string.fingerprint_upload_retry))
                                }
                            }
                            TextButton(onClick = { FingerprintSharing.share(context, recording.files) }) {
                                Text(stringResource(R.string.fingerprint_share))
                            }
                            TextButton(onClick = { onDeleteRecording(recording) }) {
                                Text(stringResource(R.string.fingerprint_delete))
                            }
                        }
                    }
                )
            }
        }
    }
}

/** During a walk: one big button per waypoint — "Leaving" the origin when starting to walk, then
 *  "Arrived at" each point — undo for a tap at the wrong moment, and finishing as soon as the walk
 *  is over instead of waiting for the timer. */
@Composable
private fun RouteMarkingControls(
    state: FingerprintRecorderState,
    onMark: () -> Unit,
    onUndo: () -> Unit,
    onFinishNow: () -> Unit
) {
    Column(Modifier.padding(bottom = 8.dp)) {
        val next = state.nextWaypoint
        if (next != null) {
            Button(
                onClick = onMark,
                colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.tertiary),
                modifier = Modifier.fillMaxWidth().heightIn(min = 64.dp)
            ) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(
                        stringResource(
                            if (state.marks.isEmpty()) R.string.fingerprint_route_leaving else R.string.fingerprint_route_arrived,
                            next.point
                        ),
                        style = MaterialTheme.typography.titleLarge,
                        fontWeight = FontWeight.Bold
                    )
                    Text(
                        stringResource(
                            R.string.fingerprint_route_progress,
                            DecimalInput.text(next.x),
                            DecimalInput.text(next.y),
                            state.marks.size + 1,
                            state.route.size
                        ),
                        style = MaterialTheme.typography.bodySmall
                    )
                }
            }
        } else {
            Text(
                pluralStringResource(R.plurals.fingerprint_route_all_marked, state.route.size, state.route.size),
                color = MaterialTheme.colorScheme.primary
            )
        }
        state.marks.lastOrNull()?.let { last ->
            TextButton(onClick = onUndo) {
                Text(
                    stringResource(
                        if (state.marks.size ==
                            1
                        ) {
                            R.string.fingerprint_route_undo_leaving
                        } else {
                            R.string.fingerprint_route_undo_arrived
                        },
                        last.point
                    )
                )
            }
        }
        Button(onClick = onFinishNow, modifier = Modifier.padding(top = 4.dp)) {
            Text(stringResource(R.string.fingerprint_route_finish))
        }
    }
}

@Composable
private fun UploadStatusText(status: UploadStatus) {
    when (status) {
        is UploadStatus.Pending -> Text(
            if (status.attempt > 1) {
                stringResource(R.string.fingerprint_upload_retrying, status.attempt)
            } else {
                stringResource(R.string.fingerprint_upload_pending)
            },
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
        is UploadStatus.Uploaded -> Text(
            pluralStringResource(R.plurals.fingerprint_upload_done, status.rows, status.rows),
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
        is UploadStatus.Failed -> Text(
            stringResource(R.string.fingerprint_upload_failed, status.reason),
            color = MaterialTheme.colorScheme.error
        )
    }
}
