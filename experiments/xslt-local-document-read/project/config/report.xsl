<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet version="1.0"
  xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <xsl:output method="text" encoding="UTF-8"/>
  <xsl:param name="labels_uri"/>
  <xsl:template match="/">
    <xsl:variable name="labels" select="document($labels_uri)/labels"/>
    <xsl:value-of select="$labels/word[@name='frequency']"/>
    <xsl:text> </xsl:text>
    <xsl:value-of select="$labels/word[@name='intent']"/>
    <xsl:text> </xsl:text>
    <xsl:value-of select="$labels/word[@name='action']"/>
    <xsl:text> </xsl:text>
    <xsl:value-of select="$labels/word[@name='audience']"/>
    <xsl:text> </xsl:text>
    <xsl:value-of select="$labels/word[@name='direction']"/>
    <xsl:text>&#10;</xsl:text>
  </xsl:template>
</xsl:stylesheet>
