package br.org.cesar.blueguide.core.dataset

import kotlin.ConsistentCopyVisibility
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json

/**
 * A point of a walking route: where the phone is meant to pass. Same rules as a recording's
 * point and position ([FingerprintLabel]), so a waypoint can always be written as one — the
 * counterpart of the iOS app's `RouteWaypoint`.
 */
@ConsistentCopyVisibility
@Serializable
data class RouteWaypoint private constructor(
    val point: String,
    /** Metres, in the same frame as the recordings' x, y and the beacons. */
    val x: Double,
    val y: Double
) {
    companion object {
        fun of(point: String, x: Double, y: Double): RouteWaypoint? {
            if (!FingerprintLabel.isToken(point) || !x.isFinite() || !y.isFinite()) return null
            return RouteWaypoint(point, x, y)
        }
    }
}

/** The moment the phone was at a waypoint, on both of the rows' clocks. */
@Serializable
data class RouteMark(
    val point: String,
    val x: Double,
    val y: Double,
    /** Same clock as the rows' `t_ms`. */
    @SerialName("t_ms") val tMs: Long,
    /** Same clock as the rows' `timestamp_ms`. */
    @SerialName("timestamp_ms") val timestampMs: Long
)

/**
 * A walking recording's route, written as `<same name>.route.json` next to its CSV and JSON —
 * the same file the iOS app writes. The rows keep the recording's own label (the starting
 * point); where the phone was at each row is worked out offline from these marks, between the
 * one before and the one after. Tools that read a recording by name (`<name>.json`) don't see
 * this file.
 */
@Serializable
data class FingerprintRoute(
    @SerialName("schema_version") val schemaVersion: Int = CURRENT_SCHEMA_VERSION,
    @SerialName("csv_file") val csvFile: String,
    val session: String,
    /** The waypoints in the order planned, including any not reached. */
    val planned: List<RouteWaypoint>,
    /** The waypoints the phone was at, in order: leaving the first, arriving at the others. */
    val marks: List<RouteMark>
) {
    fun toJson(): String = json.encodeToString(serializer(), this)

    companion object {
        const val CURRENT_SCHEMA_VERSION = 1

        /** Reads a route from either app; anything else fails with [IllegalArgumentException]. */
        fun fromJson(text: String): FingerprintRoute = try {
            json.decodeFromString(serializer(), text)
        } catch (e: SerializationException) {
            throw IllegalArgumentException("not a recording's route: ${e.message}", e)
        }

        private val json = Json {
            prettyPrint = true
            encodeDefaults = true
            ignoreUnknownKeys = true
        }
    }
}
