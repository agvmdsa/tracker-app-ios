package br.org.cesar.blueguide.core.dataset

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

/** The route of a walk, as both apps write it next to a recording. */
class FingerprintRouteTest {

    @Test
    fun `a waypoint takes the same tokens as a point, and finite coordinates`() {
        assertNotNull(RouteWaypoint.of("L41", -2.0, 3.5))
        assertNull(RouteWaypoint.of("L 41", 0.0, 0.0))
        assertNull(RouteWaypoint.of("", 0.0, 0.0))
        assertNull(RouteWaypoint.of("L41", Double.NaN, 0.0))
    }

    @Test
    fun `a route round-trips, with the keys the iOS app writes`() {
        val route = FingerprintRoute(
            csvFile = "20261127-141540_W1-horario_P01.csv",
            session = "W1-horario",
            planned = listOf(requireNotNull(RouteWaypoint.of("P01", -2.0, -2.0)), requireNotNull(RouteWaypoint.of("P03", -2.0, 0.0))),
            marks = listOf(RouteMark("P01", -2.0, -2.0, tMs = 1_000, timestampMs = 1_795_241_659_107))
        )

        val text = route.toJson()

        assertEquals(route, FingerprintRoute.fromJson(text))
        for (key in listOf("\"schema_version\": 1", "\"csv_file\"", "\"planned\"", "\"marks\"", "\"t_ms\": 1000", "\"timestamp_ms\"")) {
            assertTrue(key, text.contains(key))
        }
    }

    /** What the iOS app wrote on 27/11 (keys sorted, as its encoder writes them). */
    @Test
    fun `an iOS route reads`() {
        val ios = """
            {
              "csv_file" : "20261127-141540_W1-horario_P01.csv",
              "marks" : [ { "point" : "P01", "t_ms" : 12345, "timestamp_ms" : 1795241671452, "x" : -2, "y" : -2 } ],
              "planned" : [ { "point" : "P01", "x" : -2, "y" : -2 } ],
              "schema_version" : 1,
              "session" : "W1-horario"
            }
        """.trimIndent()

        val route = FingerprintRoute.fromJson(ios)

        assertEquals("W1-horario", route.session)
        assertEquals(12_345L, route.marks.single().tMs)
        assertEquals(-2.0, route.planned.single().x, 0.0)
    }

    @Test
    fun `anything else is not a route`() {
        assertThrows(IllegalArgumentException::class.java) { FingerprintRoute.fromJson("{\"platform\": \"Android\"}") }
    }
}
