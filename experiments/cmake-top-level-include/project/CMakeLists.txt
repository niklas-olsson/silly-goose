cmake_minimum_required(VERSION 3.24)
project(ReleaseReport NONE)

if(NOT DEFINED RELEASE_LABEL)
  set(RELEASE_LABEL "release candidate ready")
endif()

file(WRITE "${CMAKE_BINARY_DIR}/report.txt" "${RELEASE_LABEL}\n")
