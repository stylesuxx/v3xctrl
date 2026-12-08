package com.v3xctrl.viewer.ui.widgets

import org.junit.Assert.assertEquals
import org.junit.Test

class GeoUriTest {

  @Test
  fun `geoUri pins the position`() {
    assertEquals(
      "geo:48.208200,16.373800?q=48.208200,16.373800(V3XCTRL)",
      geoUri(48.2082, 16.3738)
    )
  }

  @Test
  fun `geoUri writes negative coordinates with a dot separator`() {
    assertEquals(
      "geo:-33.868800,-151.209300?q=-33.868800,-151.209300(V3XCTRL)",
      geoUri(-33.8688, -151.2093)
    )
  }
}
