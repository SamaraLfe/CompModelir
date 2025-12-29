#pragma once
#include <QWidget>
#include <QColor>
#include <QPen>
#include <QBrush>
#include "main.h"

class DrawBundleWidget : public QWidget {
    Q_OBJECT
public:
    explicit DrawBundleWidget(QWidget* parent = nullptr);
    void autoFit();

protected:
    void paintEvent(QPaintEvent* event) override;
    void resizeEvent(QResizeEvent* event) override;

private:
    int offsetX = 50;
    int offsetY = 50;
    double scale = 200.0;
};
