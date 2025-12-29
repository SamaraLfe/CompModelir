cmake_minimum_required(VERSION 3.16)
project(chain_recurrent_set_linux LANGUAGES CXX)

set(CMAKE_AUTOMOC ON)
set(CMAKE_AUTORCC ON)
set(CMAKE_AUTOUIC ON)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Qt6 COMPONENTS Widgets REQUIRED)

add_executable(chain_recurrent_linux
    src/main.cpp
    src/MainWindow.h
    src/MainWindow.cpp
    src/DrawWidget.h
    src/DrawWidget.cpp
    src/DrawWidget3D.h
    src/DrawWidget3D.cpp
    src/DrawBundleWidget.h
    src/DrawBundleWidget.cpp
    src/DrawProjectiveBundleWidget.h
    src/DrawProjectiveBundleWidget.cpp
    src/Worker.h
)

# include the root to access main.h
target_include_directories(chain_recurrent_linux PRIVATE ${CMAKE_SOURCE_DIR}/..)

# Link Qt
target_link_libraries(chain_recurrent_linux PRIVATE Qt6::Widgets)

