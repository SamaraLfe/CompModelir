#pragma once
#include <QObject>
#include <QElapsedTimer>
#include "main.h"

class Worker : public QObject {
    Q_OBJECT
public slots:
    void runInitial(double xmin, double xmax, double ymin, double ymax, int n) {
        main::xmin = xmin;
        main::xmax = xmax;
        main::ymin = ymin;
        main::ymax = ymax;
        main::MAX_ITER = n;
        QElapsedTimer t; t.start();
        main::iterate(main::MAX_ITER);
        // After building base CRM, compute invariant directions via Pf on bundle
        main::computeProjectiveBundleDirections();
        double secs = t.elapsed() / 1000.0;
        emit finished(secs, main::amount);
    }

    void runMore(int nextIter) {
        QElapsedTimer t; t.start();
        main::iterate_more(nextIter);
        main::computeProjectiveBundleDirections();
        double secs = t.elapsed() / 1000.0;
        emit finished(secs, main::amount);
    }

signals:
    void finished(double seconds, int amount);
};
